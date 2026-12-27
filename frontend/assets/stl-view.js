// The print manifest contains binary STL meshes in millimetres, Z up.
export function parseSTL(buffer) {
  const data = new DataView(buffer);
  const count = data.getUint32(80, true);
  if (!count || 84 + count * 50 !== buffer.byteLength) throw Error("Invalid binary STL");
  const vertices = new Float32Array(count * 9);
  const min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
  for (let face = 0; face < count; face++) {
    const start = 84 + face * 50 + 12;
    for (let j = 0; j < 9; j++) {
      const v = data.getFloat32(start + j * 4, true);
      if (!Number.isFinite(v)) throw Error("Invalid vertex");
      vertices[face * 9 + j] = v;
      const axis = j % 3;
      min[axis] = Math.min(min[axis], v);
      max[axis] = Math.max(max[axis], v);
    }
  }
  const size = max.map((v, i) => v - min[i]);
  const radius = Math.hypot(...size) / 2;
  if (!radius) throw Error("Empty STL");
  for (let i = 0; i < vertices.length; i++) {
    const axis = i % 3;
    vertices[i] = (vertices[i] - min[axis] - size[axis] / 2) / radius;
  }
  return {vertices, size, count};
}

export function createView(canvas) {
  const gl = canvas.getContext("webgl2", {antialias:true});
  if (!gl) throw Error("Enable WebGL 2 to preview parts.");
  const program = gl.createProgram();
  function shader(type, source) {
    const s = gl.createShader(type);
    gl.shaderSource(s, "#version 300 es\n" + source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program, s);
    gl.deleteShader(s);
  }
  shader(gl.VERTEX_SHADER, `
    layout(location=0) in vec3 vertex;
    uniform vec2 angle, scale, pan;
    out vec3 position, bary;
    void main() {
      vec2 c = cos(angle), s = sin(angle);
      vec3 p = vec3(c.x*vertex.x - s.x*vertex.y, s.x*vertex.x + c.x*vertex.y, vertex.z);
      position = vec3(p.x, c.y*p.z + s.y*p.y, s.y*p.z - c.y*p.y);
      gl_Position = vec4(position.xy * scale + pan, -position.z * 0.95, 1.);
      bary = mat3(1.)[gl_VertexID % 3];
    }`);
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    in vec3 position, bary;
    uniform bool wire;
    out vec4 color;
    void main() {
      vec3 n = normalize(cross(dFdx(position), dFdy(position)));
      float light = max(0., dot(n, normalize(vec3(-.55,.8,.55))));
      float fill = max(0., dot(n, normalize(vec3(.8,-.25,.4))));
      vec3 surface = vec3(.30,.32,.34) + vec3(.64,.61,.54)*light + .23*fill;
      if (wire) {
        vec3 edge = smoothstep(vec3(0.), fwidth(bary)*1.05, bary);
        surface = mix(vec3(.12,.15,.17),surface,min(min(edge.x,edge.y),edge.z));
      }
      color = vec4(surface,1.);
    }`);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  gl.useProgram(program);
  gl.enable(gl.DEPTH_TEST);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
  const uniform = name => gl.getUniformLocation(program, name);
  const views = {iso:[-.65,.52], front:[0,0], side:[-Math.PI/2,0], top:[0,Math.PI/2], bottom:[0,-Math.PI/2]};
  let yaw, pitch, scale, x, y, length = 0, wire = false;
  function draw() {
    const dpr = Math.min(devicePixelRatio, 2);
    const w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
    if (!w || !h) return;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!length) return;
    const k = Math.min(w,h) * scale;
    gl.uniform2f(uniform("scale"), k/w, k/h);
    gl.uniform2f(uniform("pan"), x, y);
    gl.uniform2f(uniform("angle"), yaw, pitch);
    gl.uniform1i(uniform("wire"), wire);
    gl.drawArrays(gl.TRIANGLES, 0, length);
  }
  function reset(view = "iso") {
    [yaw, pitch] = views[view];
    scale = .93;
    x = y = 0;
    draw();
  }
  function zoom(factor, px=0, py=0) {
    const next = Math.min(60, Math.max(.15, scale * factor));
    x = px + (x - px) * next / scale;
    y = py + (y - py) * next / scale;
    scale = next;
    draw();
  }
  canvas.onwheel = e => {
    e.preventDefault();
    zoom(Math.exp(-Math.sign(e.deltaY)*.14), 2*e.offsetX/canvas.clientWidth-1, 1-2*e.offsetY/canvas.clientHeight);
  };
  canvas.oncontextmenu = e => e.preventDefault();
  let drag;
  canvas.onpointerdown = e => {
    if (!e.isPrimary) return;
    canvas.setPointerCapture(e.pointerId);
    drag = {x:e.clientX, y:e.clientY, pan:e.button !== 0 || e.shiftKey};
  };
  canvas.onpointermove = e => {
    if (!drag || !canvas.hasPointerCapture(e.pointerId) || !e.isPrimary) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX;
    drag.y = e.clientY;
    if (drag.pan) {
      x += 2*dx/canvas.clientWidth;
      y -= 2*dy/canvas.clientHeight;
    } else {
      yaw += dx*.009;
      pitch += dy*.009;
    }
    draw();
  };
  canvas.onlostpointercapture = () => { drag = null; };
  new ResizeObserver(draw).observe(canvas);
  reset();
  return {
    reset, zoom,
    toggleWire() { wire = !wire; draw(); return wire; },
    set(vertices) {
      length = vertices ? vertices.length / 3 : 0;
      gl.bufferData(gl.ARRAY_BUFFER, vertices || 0, gl.STATIC_DRAW);
      reset();
    }
  };
}
