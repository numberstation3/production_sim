import { Group, Mesh, PlaneGeometry, ShaderMaterial, ShadowMaterial, Vector2 } from "three";

const SIZE = 60_000;

/** Ground with a grid of 10 mm, 100 mm and 1 m; fine lines fade out with the distance. */
export function createGround(): { object: Group; setCenter: (x: number, y: number, radius: number) => void } {
  const material = new ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: { center: { value: new Vector2() }, radius: { value: 5000 } },
    vertexShader: `
      varying vec2 p;
      void main() {
        vec4 w = modelMatrix * vec4(position, 1.0);
        p = w.xy;
        gl_Position = projectionMatrix * viewMatrix * w;
      }`,
    fragmentShader: `
      varying vec2 p;
      uniform vec2 center;
      uniform float radius;
      float lines(float cell, float width) {
        vec2 c = p / cell;
        vec2 w = fwidth(c);
        vec2 g = abs(fract(c - 0.5) - 0.5) / (w * width);
        float line = 1.0 - min(min(g.x, g.y), 1.0);
        return line * (1.0 - smoothstep(0.12, 0.45, max(w.x, w.y)));
      }
      float axis(float d) { return 1.0 - min(abs(d) / (fwidth(d) * 1.4), 1.0); }
      void main() {
        float fade = 1.0 - smoothstep(0.35, 1.0, distance(p, center) / radius);
        float a = max(max(lines(10.0, 1.0) * 0.10, lines(100.0, 1.0) * 0.20), lines(1000.0, 1.3) * 0.38);
        vec3 color = vec3(0.23, 0.30, 0.37);
        float x = axis(p.y), y = axis(p.x);
        color = mix(color, vec3(0.80, 0.20, 0.22), x);
        color = mix(color, vec3(0.15, 0.60, 0.25), y * (1.0 - x));
        a = max(a, max(x, y) * 0.55);
        gl_FragColor = vec4(color, a * fade);
      }`,
  });
  const grid = new Mesh(new PlaneGeometry(SIZE, SIZE), material);
  grid.renderOrder = -1;
  const shadow = new Mesh(new PlaneGeometry(SIZE, SIZE), new ShadowMaterial({ opacity: 0.16 }));
  shadow.position.z = -0.5;
  shadow.receiveShadow = true;
  const object = new Group();
  object.add(grid, shadow);
  return {
    object,
    setCenter: (x, y, radius) => {
      material.uniforms.center?.value.set(x, y);
      if (material.uniforms.radius) material.uniforms.radius.value = radius;
    },
  };
}
