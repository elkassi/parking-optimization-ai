import * as THREE from 'three';

// Local metres. Cars point along +Z. Geometry is built once per silhouette,
// then reused for all positions and paint colours in the drawing.
const TAU = Math.PI * 2;
const GROUND = 0.01;
const vehicles = {
  sedan: { width: 1.93, length: 4.58, belt: 0.91, roof: 1.46, front: 0.26, rear: -0.35 },
  suv: { width: 2.02, length: 4.72, belt: 1.01, roof: 1.74, front: 0.27, rear: -0.46 },
  compact: { width: 1.83, length: 3.9, belt: 0.91, roof: 1.51, front: 0.31, rear: -0.45 },
};

function mix(a, b, t) {
  return a.map((value, i) => value + t * (b[i] - value));
}

// Faceted mesh builder. A template uses a single vertex-colour attribute,
// including the darker undersides of the bodywork and the canopy.
function meshBuilder() {
  const positions = [];
  const colours = [];
  const rgb = new THREE.Color();

  function face(points, colour, tone = 1) {
    rgb.set(colour).multiplyScalar(tone);
    for (let i = 2; i < points.length; ++i) {
      positions.push(...points[0], ...points[i - 1], ...points[i]);
      for (let v = 0; v < 3; ++v) colours.push(rgb.r, rgb.g, rgb.b);
    }
  }

  function band(bottom, top, colour, tone = 1) {
    bottom.forEach((p, i) => {
      const j = (i + 1) % bottom.length;
      face([p, bottom[j], top[j], top[i]], colour, tone);
    });
  }

  function box(cx, cy, cz, width, height, length, colour, tone = 1) {
    const end = (y) =>
      [
        [-1, 1],
        [1, 1],
        [1, -1],
        [-1, -1],
      ].map(([x, z]) => [cx + (width * x) / 2, y, cz + (length * z) / 2]);
    const bottom = end(cy - height / 2),
      top = end(cy + height / 2);
    band(bottom, top, colour, tone);
    face(top, colour, tone);
    face(bottom.reverse(), colour, tone);
  }

  // A capped, tapered beam, also used for wheels and hubs.
  function beam(start, end, r0, r1, colour, segments = 8) {
    const axis = new THREE.Vector3(...end).sub(new THREE.Vector3(...start)).normalize();
    const u = new THREE.Vector3(...(Math.abs(axis.x) < 0.8 ? [1, 0, 0] : [0, 0, 1]));
    const v = new THREE.Vector3().crossVectors(axis, u).normalize();
    u.crossVectors(v, axis);
    const ring = (pt, r) =>
      Array.from({ length: segments }, (_, i) => {
        const a = (TAU * i) / segments;
        return new THREE.Vector3(...pt)
          .addScaledVector(u, Math.cos(a) * r)
          .addScaledVector(v, Math.sin(a) * r)
          .toArray();
      });
    const bottom = ring(start, r0),
      top = ring(end, r1);
    band(bottom, top, colour);
    face(top, colour);
    face(bottom.reverse(), colour);
  }

  function finish() {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(colours, 3));
    geo.computeVertexNormals();
    return geo;
  }
  return { face, band, box, beam, finish };
}

function carTemplate(type) {
  const { width: w, length: l, belt: h, roof: y, front, rear } = vehicles[type];
  const suv = type === 'suv',
    sedan = type === 'sedan';
  const paint = meshBuilder(),
    trim = meshBuilder();
  const white = 0xffffff,
    rubber = 0x20282d,
    chrome = 0xb7c4c8,
    glass = 0x344955;
  const ring = (width, bottom, top, level, bevelX, bevelZ) => {
    const x = width * w,
      f = top * l,
      b = bottom * l;
    return [
      [-x + bevelX, level, f],
      [x - bevelX, level, f],
      [x, level, f - bevelZ],
      [x, level, b + bevelZ],
      [x - bevelX, level, b],
      [-x + bevelX, level, b],
      [-x, level, b + bevelZ],
      [-x, level, f - bevelZ],
    ];
  };
  const floor = ring(0.411, -0.465, 0.465, suv ? 0.24 : 0.17, 0.15, 0.18);
  const sill = ring(0.44, -0.49, 0.49, suv ? 0.33 : 0.235, 0.15, 0.18);
  const bumper = ring(0.453, -0.5, 0.5, h * 0.52, 0.15, 0.15);
  const waist = ring(0.461, -0.495, 0.495, h * 0.83, 0.145, 0.16);
  const hood = ring(0.438, -0.466, 0.46, h, 0.16, 0.18);
  trim.face([...floor].reverse(), rubber);
  trim.band(floor, sill, rubber);
  paint.band(sill, bumper, white, 0.72);
  paint.band(bumper, waist, white);
  paint.band(waist, hood, white, 0.93);
  paint.face(hood, white);

  const lower = ring(0.431, rear, front, h, 0.082, 0.096);
  const upper = ring(
    0.36,
    rear + (sedan ? 0.142 : 0.047),
    front - (suv ? 0.121 : 0.146),
    y - 0.05,
    0.062,
    0.074,
  );
  const roof = ring(
    0.335,
    rear + (sedan ? 0.157 : 0.064),
    front - (suv ? 0.136 : 0.159),
    y,
    0.066,
    0.08,
  );
  // Narrow painted A and C posts flank each of the four glass faces.
  for (let i = 0; i < 8; ++i) {
    const j = (i + 1) % 8;
    const a = lower[i],
      b = lower[j],
      c = upper[j],
      d = upper[i];
    if (i % 2) paint.face([a, b, c, d], white);
    else if (i === 0 || i === 4) trim.face([a, b, c, d], i === 0 ? 0x415968 : glass);
    else {
      const mid = i === 2 ? 0.47 : 0.53;
      const left = [mix(a, b, mid - 0.029), mix(d, c, mid - 0.029)];
      const right = [mix(a, b, mid + 0.029), mix(d, c, mid + 0.029)];
      trim.face([a, left[0], left[1], d], glass);
      trim.face([left[0], right[0], right[1], left[1]], rubber);
      trim.face([right[0], b, c, right[1]], 0x2d414b);
    }
  }
  paint.band(upper, roof, white);
  paint.face(roof, white);
  if (suv) {
    trim.box(0, y + 0.008, -0.056 * l, 0.475 * w, 0.016, 0.246 * l, glass);
    for (const side of [-1, 1])
      trim.box(0.303 * w * side, y + 0.023, -0.081 * l, 0.042, 0.046, 0.356 * l, 0x5d6c71);
  }

  for (const side of [-1, 1]) {
    const radius = suv ? 0.353 : 0.308;
    for (const axle of [-0.313, 0.312]) {
      const pos = (x) => [side * x * w, radius, axle * l];
      trim.beam(pos(0.368), pos(0.473), radius, radius, rubber, 12);
      trim.beam(pos(0.473), pos(0.477), 0.61 * radius, 0.55 * radius, chrome, 10);
      trim.beam(pos(0.477), pos(0.48), 0.28 * radius, 0.28 * radius, 0x637178, 8);
    }
    paint.box(side * 0.451 * w, h + 0.077, (front - 0.066) * l, 0.098 * w, 0.092, 0.139, white);
    trim.box(side * 0.453 * w, h + 0.078, (front - 0.066) * l - 0.072, 0.077 * w, 0.068, 0.012, glass);
    trim.box(side * 0.31 * w, h * 0.769, 0.486 * l, 0.164 * w, 0.109, 0.027 * l, 0xf8f4e2);
    trim.box(side * 0.3 * w, h * 0.77, -0.486 * l, 0.171 * w, 0.115, 0.027 * l, 0xc25744);
  }
  trim.box(0, h * 0.512, 0.496 * l, 0.436 * w, 0.175, 0.008 * l, rubber);
  trim.box(0, h * 0.49, 0.499 * l, 0.36, 0.082, 0.002 * l, 0xe6e7e2);
  trim.box(0, h * 0.61, -0.496 * l, 0.393, 0.101, 0.008 * l, 0xe6e7e2);
  return [paint.finish(), trim.finish()];
}

function treeTemplate(type) {
  const b = meshBuilder();
  const trunk = 0x89765b;
  const shades = { round: 0x93ac73, pine: 0x63866a, cypress: 0x739367 };
  const colour = shades[type];
  b.beam([0, 0, 0], [0, 0.69, 0], 0.027, 0.012, trunk, 7);

  if (type === 'pine') {
    // Overlapping whorls with staggered tips.
    for (let i = 0; i < 4; ++i) {
      const r = 0.245 - i * 0.044,
        y = 0.211 + 0.172 * i;
      const ring = (radius, level, stagger) =>
        Array.from({ length: 18 }, (_, j) => {
          const a = (j * TAU) / 18 + i * 0.38;
          const s = j % 2 ? 0.88 : 1;
          return [radius * s * Math.cos(a), level + (j % 2) * stagger, -radius * s * Math.sin(a)];
        });
      const edge = ring(r, y, 0.033),
        crest = ring(r * 0.51, y + 0.13, 0.012);
      b.face([...edge].reverse(), colour, 0.54);
      b.band(edge, crest, colour, 0.8 + i * 0.05);
      const peak = [0, i === 3 ? 1 : y + 0.337, 0];
      crest.forEach((p, j) => b.face([p, crest[(j + 1) % crest.length], peak], colour, 1.11));
    }
  } else {
    const geo = new THREE.IcosahedronGeometry(1, 1);
    const vertices = geo.getAttribute('position');
    const clump = (cx, cy, cz, radius, height, phase) => {
      const vertex = (i) => {
        const x = vertices.getX(i),
          y = vertices.getY(i),
          z = vertices.getZ(i);
        const s = 1 + 0.064 * Math.sin(7 * x + 2 * y + phase) * Math.cos(5 * z + phase);
        return [cx + radius * x * s, cy + height * y, cz + radius * z * s];
      };
      for (let i = 0; i < vertices.count; i += 3) {
        const triangle = [vertex(i), vertex(i + 1), vertex(i + 2)];
        const altitude = (triangle[0][1] + triangle[1][1] + triangle[2][1]) / 3;
        b.face(triangle, colour, 0.6 + 0.49 * altitude + 0.047 * Math.sin(i + phase));
      }
    };
    if (type === 'cypress') {
      clump(0, 0.47, 0, 0.124, 0.334, 1);
      clump(0.005, 0.686, 0.002, 0.091, 0.314, 4);
    } else {
      for (let i = 0; i < 5; ++i) {
        const a = ((i + 0.12 * Math.sin(i)) * TAU) / 5;
        const x = 0.151 * Math.cos(a),
          z = 0.151 * Math.sin(a);
        b.beam([0, 0.236, 0], [x, 0.52, z], 0.012, 0.008, trunk, 5);
        clump(x, 0.556 + 0.069 * Math.sin(i * 3.5), z, 0.187 + 0.01 * Math.cos(i), 0.22, i);
      }
      clump(0.02, 0.74, 0, 0.255, 0.26, 7);
    }
    geo.dispose();
  }
  return b.finish();
}

// Faint local occlusion remains visible with shadow mapping disabled.
function contact(car) {
  const pos = [],
    rgba = [],
    indices = [];
  const n = 24,
    exponent = car ? 0.46 : 1;
  const curve = (x) => Math.sign(x) * Math.abs(x) ** exponent;
  const rings = [
    [0, 0.23],
    [0.67, 0.18],
    [0.86, 0.085],
    [1, 0],
  ];
  rings.forEach(([r, alpha], level) => {
    for (let i = 0; i < n; ++i) {
      const a = (TAU * i) / n;
      pos.push(r * curve(Math.cos(a)), 0, -r * curve(Math.sin(a)));
      rgba.push(0.043, 0.056, 0.065, alpha);
      if (!level) continue;
      const j = level * n + i,
        k = level * n + ((i + 1) % n);
      indices.push(j - n, j, k, j - n, k, k - n);
    }
  });
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('color', new THREE.Float32BufferAttribute(rgba, 4));
  geo.setIndex(indices);
  return geo;
}

function batch(group, name, geometry, instances, shadow = false) {
  const material = shadow
    ? new THREE.MeshBasicMaterial({
        vertexColors: true,
        transparent: true,
        depthWrite: false,
        polygonOffset: true,
        polygonOffsetFactor: -1,
        polygonOffsetUnits: -2,
      })
    : new THREE.MeshLambertMaterial({ vertexColors: true });
  const model = new THREE.InstancedMesh(geometry, material, instances.length);
  model.name = name;
  model.castShadow = model.receiveShadow = !shadow;
  const transform = new THREE.Object3D();
  instances.forEach(({ x, z, yaw, scale, tint }, index) => {
    transform.position.set(x, GROUND + (shadow ? 0.004 : 0), z);
    transform.rotation.y = yaw;
    transform.scale.set(...scale);
    transform.updateMatrix();
    model.setMatrixAt(index, transform.matrix);
    if (tint) model.setColorAt(index, tint);
  });
  group.add(model);
}

/**
 * Add optional miniature context. Width includes mirrors, length bumper to
 * bumper. Foliage radii stay within .37, .26 and .14 of the tree height
 * for round, pine and cypress silhouettes respectively.
 */
export function addProps(parent, cars = [], trees = []) {
  const group = new THREE.Group();
  group.name = 'Illustration';
  const byCar = { sedan: [], suv: [], compact: [] };
  const byTree = { round: [], pine: [], cypress: [] };
  const carShadows = [],
    treeShadows = [];
  for (const car of cars) {
    const type = Object.hasOwn(byCar, car.type) ? car.type : 'sedan';
    const ref = vehicles[type];
    const { x, z, yaw = 0, width = ref.width, length = ref.length } = car;
    const tint = new THREE.Color(car.color ?? 0xf2f1e9);
    byCar[type].push({ x, z, yaw, scale: [width / ref.width, 1, length / ref.length], tint });
    carShadows.push({ x, z, yaw, scale: [0.58 * width, 1, 0.54 * length] });
  }
  for (const [type, instances] of Object.entries(byCar)) {
    if (!instances.length) continue;
    const [paint, trim] = carTemplate(type);
    batch(group, type, paint, instances);
    batch(
      group,
      type + '-trim',
      trim,
      instances.map(({ x, z, yaw, scale }) => ({ x, z, yaw, scale })),
    );
  }
  trees.forEach((tree, i) => {
    const type = Object.hasOwn(byTree, tree.type) ? tree.type : 'round';
    const { x, z, height = 4, seed = i } = tree;
    const value = Math.sin(seed * 12.9898 + x * 0.37 + z * 0.53) * 43758.5453;
    const yaw = (value - Math.floor(value)) * TAU;
    const tint = new THREE.Color(
      0.93 + 0.14 * Math.cos(yaw),
      0.96,
      0.89 + 0.09 * Math.sin(yaw),
    ).multiplyScalar(0.96 + 0.16 * Math.cos(yaw * 2));
    byTree[type].push({ x, z, yaw, scale: [height, height, height], tint });
    const spread = height * (type === 'cypress' ? 0.14 : 0.25);
    treeShadows.push({ x, z, yaw, scale: [spread, 1, spread] });
  });
  for (const [type, instances] of Object.entries(byTree)) {
    if (instances.length) batch(group, type, treeTemplate(type), instances);
  }
  if (carShadows.length) batch(group, 'car-contact', contact(true), carShadows, true);
  if (treeShadows.length) batch(group, 'tree-contact', contact(false), treeShadows, true);
  parent.add(group);
  return group;
}
