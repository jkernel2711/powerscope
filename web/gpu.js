// Graphics test. WebGPU runs a tiled matrix multiply (2 x N^3 operations). Browsers without it draw a heavy WebGL shader instead.
// Work goes in batches of about 80 ms, the median batch counts, and any batch that overlaps a hidden tab is thrown away.
const GPU_BATCH_MS = 80, GPU_MIN_BATCHES = 5;
const middle = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? (s[(s.length - 1) >> 1] + s[s.length >> 1]) / 2 : 0; };

async function gpuMeasure(batch, work, seconds, tab, stopped) {
  let size = 1;
  for (let i = 0; i < 9 && !stopped(); i++) {
    const ms = Math.max(0.05, await batch(size));
    if (i && ms > GPU_BATCH_MS * 0.7 && ms < GPU_BATCH_MS * 1.4) break;
    size = Math.max(1, Math.min(size * 12, Math.round((size * GPU_BATCH_MS) / ms)));
  }
  const rates = [], end = performance.now() + seconds * 1000, limit = end + 25000;
  while (!stopped() && performance.now() < limit && (performance.now() < end || rates.length < GPU_MIN_BATCHES)) {
    if (document.hidden) { tab.hidden = true; await new Promise((r) => setTimeout(r, 250)); continue; }
    tab.moved = false;
    const ms = await batch(size);
    if (!tab.moved && !document.hidden && ms > 1) rates.push((work * size) / (ms / 1000));
  }
  if (!rates.length) return null;
  const fifth = Math.max(1, Math.floor(rates.length / 5));
  return { rate: middle(rates), batches: rates.length, size, spread: Math.round(((Math.max(...rates) - Math.min(...rates)) / middle(rates)) * 100),
    kept: rates.length >= 10 ? Math.round(Math.min(100, (middle(rates.slice(-fifth)) / middle(rates.slice(0, fifth))) * 100)) : null };
}

const multiplyShader = (half) => { const T = half ? "f16" : "f32"; return `${half ? "enable f16;" : ""}
@group(0) @binding(0) var<storage, read> A: array<${T}>;
@group(0) @binding(1) var<storage, read> B: array<${T}>;
@group(0) @binding(2) var<storage, read_write> C: array<${T}>;
override N: u32;
var<workgroup> left: array<${T}, 1024>;   // 64 rows x 16 columns of A
var<workgroup> right: array<${T}, 1024>;  // 16 rows x 64 columns of B
@compute @workgroup_size(16, 16)
fn main(@builtin(local_invocation_id) me: vec3<u32>, @builtin(workgroup_id) tile: vec3<u32>) {
  let row = tile.y * 64u; let col = tile.x * 64u; let id = me.y * 16u + me.x;
  var sum: array<${T}, 16>;
  for (var d = 0u; d < N; d += 16u) {
    for (var i = id; i < 1024u; i += 256u) {
      left[i] = A[(row + i / 16u) * N + d + i % 16u];
      right[i] = B[(d + i / 64u) * N + col + i % 64u];
    }
    workgroupBarrier();
    for (var k = 0u; k < 16u; k++) {
      var a: array<${T}, 4>; var b: array<${T}, 4>;
      for (var i = 0u; i < 4u; i++) { a[i] = left[(me.y * 4u + i) * 16u + k]; b[i] = right[k * 64u + me.x * 4u + i]; }
      for (var i = 0u; i < 4u; i++) { for (var j = 0u; j < 4u; j++) { sum[i * 4u + j] = fma(a[i], b[j], sum[i * 4u + j]); } }
    }
    workgroupBarrier();
  }
  for (var i = 0u; i < 4u; i++) { for (var j = 0u; j < 4u; j++) { C[(row + me.y * 4u + i) * N + col + me.x * 4u + j] = sum[i * 4u + j]; } }
}`; };
const COPY = `
@group(0) @binding(0) var<storage, read> src: array<vec4<f32>>;
@group(0) @binding(1) var<storage, read_write> dst: array<vec4<f32>>;
@compute @workgroup_size(256) fn main(@builtin(global_invocation_id) g: vec3<u32>, @builtin(num_workgroups) w: vec3<u32>) {
  let i = g.y * w.x * 256u + g.x; dst[i] = src[i] * 1.0001 + vec4<f32>(0.5); }`;

async function webgpuRun(seconds, tab, stopped) {
  const adapter = await navigator.gpu.requestAdapter({ powerPreference: "high-performance" });
  if (!adapter) throw new Error("no WebGPU graphics found");
  const wanted = ["timestamp-query", "shader-f16"].filter((f) => adapter.features.has(f));
  const device = await adapter.requestDevice({ requiredFeatures: wanted });
  let lost = "";
  device.lost.then((i) => (lost = i.message || "it was reset"));
  const U = GPUBufferUsage, clock = wanted.includes("timestamp-query");
  const times = clock && { set: device.createQuerySet({ type: "timestamp", count: 2 }), raw: device.createBuffer({ size: 16, usage: U.QUERY_RESOLVE | U.COPY_SRC }),
    out: device.createBuffer({ size: 16, usage: U.COPY_DST | U.MAP_READ }) };
  let timer = clock ? "GPU clock" : "wall clock";

  // builds one kernel; the result runs it `count` times and returns milliseconds
  const kernel = async (code, buffers, constants, x, y) => {
    const pipe = await device.createComputePipelineAsync({ layout: "auto", compute: { module: device.createShaderModule({ code }), entryPoint: "main", constants } });
    const bind = device.createBindGroup({ layout: pipe.getBindGroupLayout(0), entries: buffers.map((buffer, binding) => ({ binding, resource: { buffer } })) });
    return async (count) => {
      const list = device.createCommandEncoder();
      const pass = list.beginComputePass(clock ? { timestampWrites: { querySet: times.set, beginningOfPassWriteIndex: 0, endOfPassWriteIndex: 1 } } : {});
      pass.setPipeline(pipe);
      pass.setBindGroup(0, bind);
      for (let i = 0; i < count; i++) pass.dispatchWorkgroups(x, y);
      pass.end();
      if (clock) { list.resolveQuerySet(times.set, 0, 2, times.raw, 0); list.copyBufferToBuffer(times.raw, 0, times.out, 0, 16); }
      const start = performance.now();
      device.queue.submit([list.finish()]);
      await device.queue.onSubmittedWorkDone();
      const wall = performance.now() - start;
      if (lost) throw new Error(`the graphics driver stopped (${lost})`);
      if (!clock) return wall;
      await times.out.mapAsync(GPUMapMode.READ);
      const [a, b] = new BigInt64Array(times.out.getMappedRange().slice(0));
      times.out.unmap();
      const ms = Number(b - a) / 1e6;
      if (ms > wall * 0.3 && ms <= wall * 1.05) return ms;
      timer = "wall clock";                 // the GPU clock disagrees with real time, so do not trust it
      return wall;
    };
  };
  const N = adapter.limits.maxStorageBufferBindingSize >= 2 ** 24 ? 2048 : 1024;
  const multiply = async (half, share) => {
    const size = N * N * (half ? 2 : 4), make = () => device.createBuffer({ size, usage: U.STORAGE | U.COPY_DST });
    const set = [make(), make(), make()];
    const fill = half ? Uint16Array.from({ length: N * N }, () => 0x3000 | (Math.random() * 2047)) : Float32Array.from({ length: N * N }, () => Math.random() - 0.5);
    device.queue.writeBuffer(set[0], 0, fill);
    device.queue.writeBuffer(set[1], 0, fill.reverse());
    const found = await gpuMeasure(await kernel(multiplyShader(half), set, { N }, N / 64, N / 64), 2 * N ** 3, seconds * share, tab, stopped);
    set.forEach((b) => b.destroy());
    return found;
  };
  const half = wanted.includes("shader-f16"), full = await multiply(false, half ? 0.5 : 0.7);
  if (!full) throw new Error("no clean measurements");
  const out = { api: "webgpu", renderer: [adapter.info?.vendor, adapter.info?.architecture].filter(Boolean).join(" "),
    gflops: full.rate / 1e9, batches: full.batches, batch_ms: GPU_BATCH_MS, spread: full.spread, kept: full.kept };
  try {
    if (half) out.gflops_fp16 = (await multiply(true, 0.3))?.rate / 1e9 || null;
    const size = 2 ** 26, set = [0, 1].map(() => device.createBuffer({ size, usage: U.STORAGE | U.COPY_DST }));
    out.bandwidth = (await gpuMeasure(await kernel(COPY, set, undefined, 1024, 16), size * 2, seconds * 0.2, tab, stopped))?.rate / 1e9 || null;
  } catch { /* the main number is already in */ }
  out.timer = timer;
  device.destroy();
  return out;
}

const LOOPS = 200, OPS = 18, SHADER = `precision highp float; uniform float t;
void main() {
  vec2 p = (gl_FragCoord.xy - vec2(960., 540.)) / 540., c = vec2(-.74 + .12 * cos(t), .16 + .12 * sin(t)), z = p * 1.25; float sum = 0.;
  for (int i = 0; i < ${LOOPS}; i++) { z = vec2(z.x * z.x - z.y * z.y, 2. * z.x * z.y) + c; float r = dot(z, z); if (r > 16.) z *= 4. / sqrt(r); sum += exp(-6. * abs(r - .5)); }
  gl_FragColor = vec4(sum / 40., z * .1, 1.); }`;
async function webglRun(seconds, tab, stopped) {
  const canvas = document.createElement("canvas"), W = (canvas.width = 1920), H = (canvas.height = 1080);
  const gl = canvas.getContext("webgl", { powerPreference: "high-performance", antialias: false, depth: false, preserveDrawingBuffer: true });
  if (!gl) throw new Error("this browser has no graphics access");
  const program = gl.createProgram();
  for (const [kind, code] of [[gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0, 1); }"], [gl.FRAGMENT_SHADER, SHADER]]) {
    const s = gl.createShader(kind);
    gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(program, s);
  }
  gl.linkProgram(program); gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); gl.viewport(0, 0, W, H);
  const time = gl.getUniformLocation(program, "t"), pixel = new Uint8Array(4);
  let frame = 0;
  const batch = async (count) => {
    const start = performance.now();
    for (let i = 0; i < count; i++) { gl.uniform1f(time, frame++ * 0.01); gl.drawArrays(gl.TRIANGLES, 0, 3); }
    gl.readPixels(9, 9, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, pixel);   // cannot return before the drawing is really done
    const ms = performance.now() - start;
    await new Promise((r) => setTimeout(r));
    return ms;
  };
  const found = await gpuMeasure(batch, W * H * LOOPS * OPS, seconds, tab, stopped);
  if (!found) throw new Error("no clean measurements");
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return { api: "webgl", estimated: true, renderer: gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER), timer: "wall clock",
    gflops: found.rate / 1e9, batches: found.batches, batch_ms: GPU_BATCH_MS, spread: found.spread, kept: found.kept };
}

async function runGraphics(seconds, stopped) {
  const tab = { moved: false, hidden: document.hidden }, watch = () => { tab.moved = true; tab.hidden ||= document.hidden; };
  document.addEventListener("visibilitychange", watch);
  const ua = navigator.userAgent, name = [["Edge", /Edg\/(\d+)/], ["Firefox", /Firefox\/(\d+)/], ["Chrome", /Chrome\/(\d+)/], ["Safari", /Version\/([\d.]+)/]].find(([, re]) => re.test(ua));
  try {
    let out, why = "";
    if (navigator.gpu) out = await webgpuRun(seconds, tab, stopped).catch((e) => { why = e.message; });
    else why = "this browser has no WebGPU";
    out ||= { ...(await webglRun(seconds, tab, stopped)), fallback_reason: why };
    out.valid = out.batches >= GPU_MIN_BATCHES;
    if (!out.valid) out.invalid_reason = tab.hidden ? "the tab was hidden during the test" : "too few clean measurements";
    return { ...out, browser: name ? `${name[0]} ${ua.match(name[1])[1]}` : "Unknown browser" };
  } catch (e) {
    return tab.hidden ? { gflops: null, api: "none", valid: false, invalid_reason: "the tab was hidden during the test" } : { error: e.message };
  } finally { document.removeEventListener("visibilitychange", watch); }
}
