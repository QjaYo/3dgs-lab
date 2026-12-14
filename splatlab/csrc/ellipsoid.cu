// Inference only. The candidate lists, splat order, alpha filter and early
// termination match gsplat classic. A sample must also hit the 3D shell.
#include <torch/extension.h>
#include <ATen/cuda/CUDAContext.h>
#include <c10/cuda/CUDAException.h>
#include <c10/cuda/CUDAGuard.h>
#include <optional>
#include <type_traits>

namespace {
constexpr int tile = 8;
constexpr int block_size = tile * tile;
constexpr int panel_count = 16;
constexpr int nodes_per_panel = 8;

struct Ellipsoid {
    // Rows of diag(1/sigma) R^T. The fourth components store the center.
    float4 a, b, c;
};
struct Candidate {
    int id;
    float2 center;
    float3 conic;
    float opacity;
};

__device__ __forceinline__ float3 xyz(float4 a) {
    return {a.x, a.y, a.z};
}
__device__ __forceinline__ float dot(float3 a, float3 b) {
    return a.x*b.x + a.y*b.y + a.z*b.z;
}
__device__ __forceinline__ float3 scale(float3 a, float s) {
    return {a.x*s, a.y*s, a.z*s};
}
__device__ __forceinline__ float3 add(float3 a, float3 b) {
    return {a.x+b.x, a.y+b.y, a.z+b.z};
}
__device__ __forceinline__ float3 cross3(float3 a, float3 b) {
    return {a.y*b.z-a.z*b.y, a.z*b.x-a.x*b.z, a.x*b.y-a.y*b.x};
}
__device__ __forceinline__ float3 normalized(float3 a) {
    return scale(a, rsqrtf(fmaxf(dot(a,a), 1e-30f)));
}
__device__ __forceinline__ float3 local(const Ellipsoid& m, float3 d) {
    return {dot(xyz(m.a),d), dot(xyz(m.b),d), dot(xyz(m.c),d)};
}

__device__ __forceinline__ bool hit(const Ellipsoid& m, float3 eye, float3 ray,
                                    float radius2, float& t, float3& normal) {
    // Recenter near the primitive before changing units. In the unit sphere
    // frame, perpendicular distance via a cross product avoids subtracting
    // two almost equal squared lengths for very flat Gaussians.
    float3 v = {eye.x-m.a.w, eye.y-m.b.w, eye.z-m.c.w};
    float t0 = -dot(v,ray);
    float3 b = local(m,add(v,scale(ray,t0)));
    float3 u = local(m,ray);
    float inv = rsqrtf(dot(u,u));
    u = scale(u,inv);
    float3 off = cross3(b,u);
    float discriminant = radius2 - dot(off,off);
    if (discriminant < 0.f) return false;
    float root = sqrtf(discriminant);
    t = t0 - (dot(b,u) + root)*inv;
    if (t <= 0.f) return false;
    float3 h = add(cross3(u,off),scale(u,-root));
    // h = B(hit-center), outward normal = normalize(B^T h).
    normal = normalized(add(add(scale(xyz(m.a),h.x),scale(xyz(m.b),h.y)),
                            scale(xyz(m.c),h.z)));
    return true;
}

__device__ __forceinline__ float srgb(float x) {
    return x <= .0031308f ? 12.92f*x : 1.055f*__powf(x, 1.f/2.4f)-.055f;
}

__device__ __forceinline__ float3 shade(float3 ray, float3 normal, float t,
            float3 light_from_eye, float4 material, float roughness, float f0,
            float power, float ambient) {
    float3 delta = add(light_from_eye,scale(ray,-t));
    float3 l = normalized(delta), v = scale(ray,-1.f);
    float3 h = normalized(add(v,l));
    float nv = __saturatef(dot(normal,v)), nl = __saturatef(dot(normal,l));
    float nh = __saturatef(dot(normal,h)), m = 1.f-__saturatef(dot(v,h));
    float fresnel = f0+(1.f-f0)*m*m*m*m*m;
    float a2 = roughness*roughness;
    a2 *= a2;
    float k = (1.f+roughness)*(1.f+roughness)*.125f;
    float d = 1.f+(a2-1.f)*nh*nh;
    float g = nl/fmaxf((nv*(1.f-k)+k)*(nl*(1.f-k)+k),.0001f);
    // GGX direct lighting with a Schlick Fresnel approximation. Visibility is per primitive.
    // Power is the irradiance multiplier at the reference distance 2.4.
    float e = power*2.4f*2.4f*material.w/fmaxf(dot(delta,delta),.001f);
    float diffuse = ambient+e*(1.f-fresnel)*nl;
    float spec = e*fresnel*.25f*a2*g/fmaxf(d*d,1e-6f);
    return {srgb(material.x*diffuse+spec), srgb(material.y*diffuse+spec),
            srgb(material.z*diffuse+spec)};
}

// Downward rectangular emitters, integrated in linear RGB at each front hit.
// Segment visibility at each quadrature node is cached at the splat center.
__device__ float3 shade_panels(float3 eye, float3 ray, float3 n, float t, float4 mat,
        float roughness, float f0, float radiance, float ambient,
        const float4* nodes, const uint8_t* visibility, unsigned mask) {
    float3 p = add(eye,scale(ray,t));
    float3 v = scale(ray,-1.f);
    float nv = __saturatef(dot(n,v));
    float a2 = roughness*roughness;
    a2 *= a2;
    float k = (1.f+roughness)*(1.f+roughness)*.125f;
    float gview = nv*(1.f-k)+k;
    float diffuse = ambient, spec = 0.f;
    while (mask && radiance>0.f) {
        int slot = __ffs(mask)-1;
        mask &= mask-1;
        #pragma unroll 2
        for (int j=0; j<nodes_per_panel; ++j) {
            int index = slot*nodes_per_panel+j;
            float4 light = nodes[index];
            float3 delta = add(xyz(light),scale(p,-1.f));
            if (delta.y <= 0.f) continue;
            float d2 = dot(delta,delta);
            float3 l = scale(delta,rsqrtf(fmaxf(d2,1.e-12f)));
            float nl = dot(n,l);
            if (nl <= 0.f) continue;
            // Bound the near-field singularity with the projected solid
            // angle of a small equivalent disk.
            float omega = light.w*l.y/(d2+.318309886f*light.w);
            float e = radiance*omega*(float(visibility[index])/255.f);
            float vh = sqrtf(__saturatef(.5f*(1.f+dot(v,l))));
            float nh = __saturatef((nv+nl)/fmaxf(2.f*vh,1.e-6f));
            float m = 1.f-vh;
            float fresnel = f0+(1.f-f0)*m*m*m*m*m;
            float d = 1.f+(a2-1.f)*nh*nh;
            float g = nl/fmaxf(gview*(nl*(1.f-k)+k),.0001f);
            diffuse += e*(1.f-fresnel)*nl;
            spec += e*fresnel*.25f*a2*g/fmaxf(d*d,1.e-6f);
        }
    }
    return {srgb(mat.x*diffuse+spec),srgb(mat.y*diffuse+spec),srgb(mat.z*diffuse+spec)};
}

template<bool panels>
__global__ void raster(const Ellipsoid* shapes, const float4* material,
        const float2* centers, const float3* conics, const float* opacity,
        const int64_t* offsets, const int* ids, int count, int w, int h,
        const float3* camera, float radius2, float roughness, float f0,
        float power, float ambient, bool normals, float4* output, int node_count,
        const float4* nodes, const uint8_t* visibility, unsigned mask) {
    const int id = threadIdx.x, bin = blockIdx.x + gridDim.x * blockIdx.y;
    const int x = blockIdx.x*tile + id%tile, y = blockIdx.y*tile + id/tile;
    const int end = (bin+1 < gridDim.x*gridDim.y) ? int(offsets[bin+1]) : count;
    float px = x+.5f, py = y+.5f;
    float3 eye = camera[0], light = camera[1];
    float3 ray = normalized(add(camera[4],add(scale(camera[2],px),scale(camera[3],py))));
    float tr = 1.f;
    float3 color = {0.f,0.f,0.f};
    __shared__ Candidate group[block_size];
    bool done = x >= w || y >= h;
    for (int start=int(offsets[bin]); start<end; start+=block_size) {
        if (__syncthreads_count(!done) == 0) break;
        if (start+id < end) {
            int g = ids[start+id];
            group[id] = {g,centers[g],conics[g],opacity[g]};
        }
        __syncthreads();
        int n = min(end-start,block_size);
        for (int j=0; j<n && !done; ++j) {
            Candidate splat = group[j];
            float dx = splat.center.x-px, dy = splat.center.y-py;
            float3 c = splat.conic;
            float sigma = .5f*(c.x*dx*dx + c.z*dy*dy)+c.y*dx*dy;
            float alpha = fminf(.99f, splat.opacity * __expf(-sigma));
            if (sigma < 0.f || alpha < 1.f/255.f) continue;
            float distance;
            float3 normal;
            if (!hit(shapes[splat.id],eye,ray,radius2,distance,normal)) continue;
            float next = tr*(1.f-alpha);
            if (next <= 1e-4f) { done = true; break; }
            float3 rgb;
            if constexpr (panels) {
                rgb = shade_panels(eye,ray,normal,distance,material[splat.id],roughness,f0,
                                   power,ambient,nodes,visibility+int64_t(splat.id)*node_count,mask);
            } else {
                rgb = normals ? scale(add(normal,make_float3(1,1,1)),.5f) :
                    shade(ray,normal,distance,light,material[splat.id],roughness,f0,power,ambient);
            }
            color = add(color,scale(rgb,tr*alpha));
            tr = next;
        }
    }
    if (x<w && y<h) {
        float bg = panels ? 0.f : tr;
        output[y*w+x] = {color.x+bg,color.y+bg,color.z+bg,1.f-tr};
    }
}
} // namespace

torch::Tensor render(torch::Tensor shapes, torch::Tensor material,
        torch::Tensor centers, torch::Tensor conics, torch::Tensor opacity,
        torch::Tensor offsets, torch::Tensor ids, torch::Tensor camera,
        int w, int h, double radius, double roughness, double f0, double power,
        double ambient, bool normals, std::optional<torch::Tensor> nodes,
        std::optional<torch::Tensor> visibility, int64_t mask) {
    int n = shapes.size(0);
    for (auto t : {shapes, material, centers, conics, opacity, camera, offsets, ids})
        TORCH_CHECK(t.is_cuda() && t.is_contiguous() && t.device()==shapes.device());
    for (auto t : {shapes, material, centers, conics, opacity, camera})
        TORCH_CHECK(t.scalar_type()==torch::kFloat32);
    TORCH_CHECK(shapes.numel()==12LL*n && material.numel()==4LL*n && camera.numel()==15);
    TORCH_CHECK(centers.numel()==2LL*n && conics.numel()==3LL*n && opacity.numel()==n);
    TORCH_CHECK(w>0 && h>0 && ids.numel()<INT_MAX);
    c10::cuda::CUDAGuard guard(shapes.device());
    dim3 grid((w+tile-1)/tile,(h+tile-1)/tile);
    TORCH_CHECK(offsets.numel()==grid.x*grid.y);
    auto image = torch::empty({h,w,4},shapes.options());
    TORCH_CHECK(nodes.has_value()==visibility.has_value());
    const int node_count = nodes ? nodes->size(0) : 0;
    if (nodes) {
        TORCH_CHECK(node_count > 0 && node_count <= panel_count*nodes_per_panel && node_count % nodes_per_panel == 0);
        TORCH_CHECK(nodes->device()==shapes.device() && visibility->device()==shapes.device());
        TORCH_CHECK(nodes->scalar_type()==torch::kFloat32 && visibility->scalar_type()==torch::kUInt8);
        TORCH_CHECK(nodes->is_contiguous() && visibility->is_contiguous());
        TORCH_CHECK(nodes->numel()==4*node_count && visibility->numel()==int64_t(n)*node_count);
        TORCH_CHECK(mask>=0 && mask<(1LL<<(node_count/nodes_per_panel)));
    }
    auto launch = [&](auto use_panels) {
      raster<decltype(use_panels)::value><<<grid,block_size,0,at::cuda::getCurrentCUDAStream()>>>(
        reinterpret_cast<Ellipsoid*>(shapes.data_ptr<float>()),
        reinterpret_cast<float4*>(material.data_ptr<float>()),
        reinterpret_cast<float2*>(centers.data_ptr<float>()),
        reinterpret_cast<float3*>(conics.data_ptr<float>()),opacity.data_ptr<float>(),
        offsets.data_ptr<int64_t>(),ids.data_ptr<int>(),int(ids.numel()),w,h,
        reinterpret_cast<float3*>(camera.data_ptr<float>()),radius*radius,roughness,
        f0,power,ambient,normals,reinterpret_cast<float4*>(image.data_ptr<float>()),node_count,
        nodes ? reinterpret_cast<const float4*>(nodes->data_ptr<float>()) : nullptr,
        visibility ? visibility->data_ptr<uint8_t>() : nullptr,mask);
    };
    if (nodes) launch(std::true_type{}); else launch(std::false_type{});
    C10_CUDA_KERNEL_LAUNCH_CHECK();
    return image;
}

PYBIND11_MODULE(TORCH_EXTENSION_NAME, m) { m.def("render", &render); }
