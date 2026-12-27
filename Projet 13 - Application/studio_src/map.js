// Metres in the survey, Y up in Three.js. Decorative context never enters a solve.
import * as T from 'three';
import { addProps } from './props.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
const TAU = Math.PI * 2,
  rad = Math.PI / 180;
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const midpoint = ([x, y], [u, v]) => [(x + u) / 2, (y + v) / 2];
const offset = ([x, y], a, d) => [x + Math.cos(a) * d, y + Math.sin(a) * d];
const length = ([x, y], [u, v]) => Math.hypot(x - u, y - v);
const direction = ([x, y], [u, v]) => Math.atan2(v - y, u - x);
const seedGenerator = () => {
  let s = 911;
  return () => (s = (Math.imul(1664525, s) + 1013904223) >>> 0) / 4294967296;
};
const shapes = (g) =>
  g?.type === 'Polygon' ? [g.coordinates] : g?.type === 'MultiPolygon' ? g.coordinates : [];
const lines = (g) =>
  g?.type === 'LineString' ? [g.coordinates] : g?.type === 'MultiLineString' ? g.coordinates : [];
function bbox(points) {
  const x = points.map((p) => p[0]),
    y = points.map((p) => p[1]);
  const x0 = Math.min(...x),
    y0 = Math.min(...y),
    w = Math.max(...x) - x0,
    h = Math.max(...y) - y0;
  return { x0, y0, w, h, cx: x0 + w / 2, cy: y0 + h / 2, span: Math.max(w, h, 0.1) };
}
const ringOf = (d) => shapes(d.plan.emprise)[0][0];
function path(ctx, pts, close = true) {
  pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  if (close) ctx.closePath();
}
function paint(ctx, geo, fill, stroke, width = 0.1) {
  for (const polygon of shapes(geo)) {
    ctx.beginPath();
    polygon.forEach((pts) => path(ctx, pts));
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill('evenodd');
    }
    if (stroke) {
      ctx.lineWidth = width;
      ctx.strokeStyle = stroke;
      ctx.stroke();
    }
  }
  for (const ln of lines(geo)) strokePath(ctx, ln, stroke || fill, width);
}
function strokePath(ctx, pts, color, width, dash = []) {
  ctx.beginPath();
  path(ctx, pts, false);
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.setLineDash(dash);
  ctx.stroke();
  ctx.setLineDash([]);
}
function dot(ctx, p, r, color) {
  ctx.beginPath();
  ctx.arc(...p, r, 0, TAU);
  ctx.fillStyle = color;
  ctx.fill();
}
function local(ctx, p, angle, fn) {
  ctx.save();
  ctx.translate(...p);
  ctx.rotate(angle);
  fn();
  ctx.restore();
}
function arrow(ctx, p, angle, size = 1) {
  local(ctx, p, angle, () => {
    ctx.scale(size, size);
    ctx.fillStyle = '#ffffffed';
    ctx.beginPath();
    path(ctx, [
      [-1.12, -0.113],
      [0.19, -0.113],
      [0.15, -0.43],
      [1.14, 0],
      [0.15, 0.43],
      [0.19, 0.113],
      [-1.12, 0.113],
    ]);
    ctx.fill();
  });
}
function pmr(ctx, p, angle) {
  local(ctx, p, angle, () => {
    ctx.strokeStyle = 'white';
    ctx.lineWidth = 0.115;
    ctx.beginPath();
    ctx.arc(-0.16, -0.18, 0.44, 0.56, 4.92);
    ctx.stroke();
    dot(ctx, [0.04, 0.63], 0.155, 'white');
    strokePath(
      ctx,
      [
        [0, 0.4],
        [-0.06, -0.05],
        [0.36, -0.05],
        [0.56, -0.44],
        [0.73, -0.4],
      ],
      'white',
      0.125,
    );
    strokePath(
      ctx,
      [
        [-0.01, 0.23],
        [0.33, 0.23],
      ],
      'white',
      0.11,
    );
  });
}
const palette = [
  '#f8f8f3',
  '#eef1ef',
  '#f5f6f5',
  '#b0bbbf',
  '#91a1a8',
  '#e8e7e2',
  '#48545b',
  '#33505e',
  '#eeeeee',
  '#d9e1e0',
  '#537081',
  '#fafafa',
  '#50616a',
  '#a15334',
  '#e4e6e8',
];
function labels(layout) {
  let pmr = 0,
    regular = 0;
  return layout.places.map((s) =>
    s.type === 'PMR'
      ? 'PMR ' + String(++pmr).padStart(2, '0')
      : 'S' + String(++regular).padStart(2, '0'),
  );
}
function drawParking(ctx, data, l, opts, env) {
  const { technical, layers } = opts;
  const { cars, trees, rng, box } = env;
  const edge = ringOf(data);
  const doorColors = {
    acces_vehicule: '#008064',
    acces_pieton: '#497996',
    porte: '#c58643',
    escalier: '#b28761',
    rampe: '#ad8264',
    exclusion: '#c2b5a3',
    ascenseur: '#716c8d',
    mur: '#526067',
    poteau: '#945a43',
  };
  paint(ctx, data.plan.emprise, technical ? '#fff' : '#cdd4c7', '#f6f5f1', 0.68);
  ctx.save();
  ctx.beginPath();
  path(ctx, edge);
  ctx.clip();
  if (l) {
    if (!technical) {
      // The free surface is rendered as neutral landscaping, distinct from the stalls.
      paint(ctx, l.surface_libre, '#b8c9ad', '#dcded2', 0.1);
      for (const area of shapes(l.surface_libre)) {
        const b = bbox(area[0]);
        if (b.h < 1.2 || b.w < 1.2) continue;
        ctx.save();
        ctx.beginPath();
        area.forEach((v) => path(ctx, v));
        ctx.clip('evenodd');
        for (let i = 0; i < 85; i++)
          dot(ctx, [b.x0 + rng() * b.w, b.y0 + rng() * b.h], 0.1 + rng() * 0.38, '#ebeee619');
        ctx.restore();
      }
    }
    if (layers.roads) {
      paint(ctx, l.voie, technical ? '#d8e0e7' : '#596670', '#f6f6f1', 0.21);
      for (const acc of l.acces_adaptatifs || []) {
        if (acc.chemin_raccordement) {
          paint(
            ctx,
            acc.chemin_raccordement,
            technical ? '#cfe3ee' : '#4a6475',
            technical ? '#3b7696' : '#cfe3ee',
            0.16,
          );
        }
        if (acc.zone_manoeuvre) {
          paint(
            ctx,
            acc.zone_manoeuvre,
            technical ? '#fde68acc' : '#7b6b4b',
            technical ? '#b45309' : '#f59e0b',
            0.16,
          );
          for (const poly of shapes(acc.zone_manoeuvre)) {
            const mb = bbox(poly[0]);
            ctx.save();
            ctx.beginPath();
            poly.forEach((ring) => path(ctx, ring));
            ctx.clip('evenodd');
            const spanM = mb.w + mb.h + 4;
            for (let t = -spanM; t < spanM; t += 1.05) {
              strokePath(
                ctx,
                [
                  [mb.x0 + t, mb.y0 - 1],
                  [mb.x0 + t + mb.h + 2, mb.y0 + mb.h + 1],
                ],
                technical ? '#d9770688' : '#fde68a66',
                0.11,
              );
            }
            ctx.restore();
          }
        }
        for (const ln of lines(acc.axe_raccordement)) {
          strokePath(ctx, ln, technical ? '#1d4ed8' : '#bae6fd', 0.12, [0.9, 0.7]);
          if (ln.length >= 2) {
            const midIdx = Math.floor(ln.length / 2);
            const pA = ln[Math.max(0, midIdx - 1)],
              pB = ln[midIdx];
            if (length(pA, pB) > 0.4) {
              arrow(ctx, midpoint(pA, pB), direction(pA, pB), technical ? 0.46 : 0.85);
            }
          }
        }
        for (const seg of lines(acc.seuil)) {
          strokePath(ctx, seg, '#0891b2', technical ? 0.42 : 0.52);
          seg.forEach((pt) => dot(ctx, pt, 0.24, '#0891b2'));
        }
      }
      const axes = l.axes_allees || [l.axe_voie],
        links = l.axes_liaison || [];
      for (const ln of [...axes, ...links].flatMap(lines)) {
        for (let j = 1; j < ln.length; j++) {
          const a = ln[j - 1],
            b = ln[j],
            len = length(a, b),
            rot = direction(a, b);
          strokePath(ctx, [a, b], technical ? '#708394' : '#ede9d6b8', 0.105, [1.28, 1.1]);
          if (len > 8) {
            const w = data.parametres.aisle_width / 4;
            const sign = links.some((g) => g.coordinates === ln) ? 1 : -1;
            for (let side of [1, -1]) {
              for (let i = 0, n = Math.ceil(len / 24); i < n; i++) {
                const t = (len * (i + (side === 1 ? 0.35 : 0.63))) / n;
                const p = offset(offset(a, rot, t), rot + Math.PI / 2, w * side * sign);
                if (
                  sign === 1 ||
                  links.flatMap(lines).some((pts) => pts.some((q) => length(p, q) < w * 2.6))
                )
                  continue;
                if (technical) dot(ctx, p, 0.52, '#79909d');
                arrow(ctx, p, rot + (side * sign > 0 ? Math.PI : 0), technical ? 0.44 : 0.94);
              }
            }
          }
        }
      }
    }
    if (layers.stalls) {
      const names = labels(l);
      l.places.forEach((s, i) => {
        const acc = s.type === 'PMR',
          pts = s.geometrie.coordinates[0];
        paint(
          ctx,
          s.geometrie,
          acc ? '#3686d6' : technical ? '#d6eee6' : '#80969b',
          technical ? '#298572' : '#fbfffe',
          technical ? 0.065 : 0.11,
        );
        let [a, b, c, d] = pts;
        let front = midpoint(a, b),
          back = midpoint(c, d),
          center = midpoint(front, back);
        let rot = direction(a, b),
          along = direction(front, back),
          cross = Math.sin(along - rot);
        const theta = along - Math.PI / 2;
        if (s.angle === 0) {
          along = rot;
          center = midpoint(a, c);
        }
        if (s.angle > 0 && s.angle < 90) {
          along = rot + Math.sign(cross) * s.angle * rad;
          center = midpoint(b, d);
        }
        if (acc) {
          const p = offset(center, rot, -data.parametres.transfer_width / 2);
          pmr(ctx, p, theta);
          if (s.transfert) {
            let [a, b, c, d] = s.transfert.coordinates[0];
            paint(ctx, s.transfert, '#3989d2', '#fff', 0.07);
            ctx.save();
            ctx.beginPath();
            path(ctx, s.transfert.coordinates[0]);
            ctx.clip();
            local(ctx, a, direction(a, b), () => {
              for (let t = -6; t < 7; t += 0.42)
                strokePath(
                  ctx,
                  [
                    [0, t],
                    [2, t + 2],
                  ],
                  'white',
                  0.075,
                );
            });
            ctx.restore();
          }
        } else if (!technical && layers.cars && rng() < 0.39) {
          const type = ['sedan', 'suv', 'compact', 'sedan'][Math.floor(rng() * 4)];
          cars.push({
            x: center[0] - box.cx,
            z: box.cy - center[1],
            yaw: Math.PI / 2 + along + (rng() > 0.44 ? Math.PI : 0),
            color: palette[Math.floor(rng() * palette.length)],
            type,
            width: Math.min(s.largeur_m * 0.79, 1.9),
            length: Math.min(s.profondeur_m * 0.87, type === 'compact' ? 3.85 : 4.36),
          });
        } else if (technical && l.places.length < 130) {
          local(ctx, center, 0, () => {
            ctx.scale(1, -1);
            ctx.fillStyle = '#386c60';
            ctx.font = '600 .72px Inter, sans-serif';
            ctx.textAlign = 'center';
            ctx.fillText(names[i], 0, 0.21, 2.12);
          });
        }
      });
    }
    if (layers.pmr) paint(ctx, l.cheminement_pieton, technical ? '#fce2a2' : '#e7cca3', '#fff9de', 0.08);
  }
  ctx.restore();
  if (layers.features)
    for (const feat of data.features || []) {
      if (['emprise', 'ignore'].includes(feat.kind)) continue;
      const g = feat.geometry,
        col = doorColors[feat.kind] || '#8d776d';
      paint(ctx, g, col, col, feat.kind.startsWith('acces') ? 0.46 : 0.15);
      if (g.type === 'Point') dot(ctx, g.coordinates, 0.35, col);
    }
  if (layers.edge) {
    strokePath(ctx, edge, technical ? '#13664d' : '#e7fff6', technical ? 0.16 : 0.32);
    if (!technical) strokePath(ctx, edge, '#007755', 0.16, [1.05, 0.32]);
  }
}
function drawCity(ctx, geo, env, layout) {
  const { rng, box, trees, buildings } = env,
    { cx, cy, span } = box;
  const edge = geo.coordinates[0],
    scale = clamp(span / 58, 0.6, 2);
  ctx.save();
  ctx.fillStyle = '#f1f2ef';
  ctx.fillRect(cx - span * 2, cy - span * 2, 4 * span, 4 * span);
  // Generous pale context, with roads at the edge of the study site.
  ctx.lineJoin = 'round';
  for (const [width, color] of [
    [24, '#d8dcda'],
    [23.7, '#ebece9'],
    [20, '#f9f9f6'],
    [19.5, '#d3d8d8'],
    [5, '#f6f6f3'],
    [4.4, '#e4e6e2'],
  ]) {
    strokePath(ctx, edge, color, width * scale);
  }
  // Keep illustrative objects clear of the parcel and of the calculated aisle ends.
  const side =
    edge
      .slice(1)
      .reduce(
        (area, [x, y], i) => area + (edge[i][0] - cx) * (y - cy) - (x - cx) * (edge[i][1] - cy),
        0,
      ) > 0
      ? -1
      : 1;
  const ends = [
    ...(layout?.axes_allees || []),
    ...(layout?.axes_liaison || []),
    ...(layout?.acces_adaptatifs || []).flatMap((a) => [a.seuil, a.axe_raccordement].filter(Boolean)),
  ]
    .flatMap(lines)
    .filter((pts) => pts.length)
    .flatMap((pts) => [pts[0], pts[pts.length - 1]]);
  const parcel = new Path2D();
  edge.forEach(([x, y], i) => (i ? parcel.lineTo(x, y) : parcel.moveTo(x, y)));
  parcel.closePath();
  function clearOfSite(x, y, r) {
    ctx.save();
    ctx.resetTransform();
    ctx.lineWidth = 2 * r;
    const clear = !ctx.isPointInPath(parcel, x, y) && !ctx.isPointInStroke(parcel, x, y);
    ctx.restore();
    return clear;
  }
  for (let i = 1; i < edge.length; i++) {
    const a = edge[i - 1],
      b = edge[i],
      ang = direction(a, b),
      len = length(a, b);
    if (len < 0.4 * scale) continue;
    const point = (along, dist) =>
      offset(offset(a, ang, along), ang + (side * Math.PI) / 2, dist * scale);
    if (len > 6 * scale)
      strokePath(ctx, [point(-0.8, 5.95), point(len + 0.8, 5.95)], '#f9faf9', 0.105 * scale, [
        1.7 * scale,
        1.8 * scale,
      ]);
    for (let t = 0.4; t < len; t += 1.9 * scale)
      strokePath(ctx, [point(t, 0.18), point(t, 2.17)], '#d3d8d4', 0.035 * scale);
    for (let t = 3.4 * scale; t < len - 1.5 * scale; t += (4.6 + rng() * 4.5) * scale) {
      const [x, y] = point(t, 11.1),
        height = (3.35 + rng() * 2.4) * scale;
      if (!clearOfSite(x, y, height * 0.55)) continue;
      trees.push({
        x: x - cx,
        z: cy - y,
        height,
        type: rng() < 0.82 ? 'round' : 'cypress',
        seed: i * 345 + t * 47,
      });
    }
    for (let t = (1 + rng() * 4) * scale; t < len - 1.2 * scale; t += (5 + rng() * 5) * scale) {
      if (Math.abs(t - len / 2) < 3.7 * scale || rng() < 0.3) continue;
      const [x, y] = point(t, 1.35);
      const height = (2.1 + rng() * 2.45) * scale;
      const radius = (layout?.indicateurs.largeur_voie_m || 6) / 2 + 2 * scale;
      if (!clearOfSite(x, y, scale) || ends.some((p) => length([x, y], p) < radius)) continue;
      dot(ctx, [x, y], 0.54 * scale, '#b8c3ac');
      trees.push({
        x: x - cx,
        z: cy - y,
        height,
        type: rng() < 0.24 ? 'cypress' : 'round',
        seed: t * 431 + i,
      });
    }
    if (len < 10 * scale) continue;
    const which = i % 2 ? len * 0.27 : len * 0.73;
    for (let j = 0; j < 10; j++) {
      const d = 2.78 + 0.68 * j;
      strokePath(
        ctx,
        [point(which - 1.32 * scale, d), point(which + 1.32 * scale, d)],
        '#fafbf9',
        0.36 * scale,
      );
    }
    // The blocks are schematic; they are kept fully outside the parcel.
    for (let t = 8 * scale; t < len; ) {
      const w = (8 + rng() * 12) * scale,
        h = (8 + rng() * 10) * scale;
      const [x, y] = point(t, 14 + h / (2 * scale));
      const height = (2.35 + rng() * 4.95) * scale;
      if (clearOfSite(x, y, Math.hypot(w, h) / 2 + height))
        buildings.push({ x: x - cx, z: cy - y, w, h, r: ang, height });
      t += w + scale * (4 + rng() * 4);
    }
  }
  ctx.restore();
}
function drawGround(data, layout, settings) {
  const box = bbox(ringOf(data)),
    { span, cx, cy } = box,
    size = span * 2.6;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 3072;
  const ctx = canvas.getContext('2d');
  ctx.translate(canvas.width / 2, canvas.height / 2);
  ctx.scale(canvas.width / size, -canvas.width / size);
  ctx.translate(-cx, -cy);
  const env = { box, trees: [], cars: [], buildings: [], rng: seedGenerator(), size, canvas };
  if (settings.layers.context && !settings.technical) drawCity(ctx, data.plan.emprise, env, layout);
  else {
    ctx.fillStyle = '#f3f5f4';
    ctx.fillRect(cx - size / 2, cy - size / 2, size, size);
    const step = span > 130 ? 5 : span > 70 ? 2 : 1;
    for (let i = -size; i <= size; i += step) {
      const col = i % (step * 5) === 0 ? '#dce1de' : '#e9ece9';
      strokePath(
        ctx,
        [
          [cx + i, cy - size],
          [cx + i, cy + size],
        ],
        col,
        step * 0.034,
      );
      strokePath(
        ctx,
        [
          [cx - size, cy + i],
          [cx + size, cy + i],
        ],
        col,
        step * 0.034,
      );
    }
  }
  // The car arrangement stays the same when the surroundings are hidden.
  env.rng = seedGenerator();
  drawParking(ctx, data, layout, settings, env);
  return env;
}

function dispose(root) {
  const seen = new Set();
  root.traverse((o) => {
    for (const item of [o.geometry, o.material?.map, o.material, o.shadow, o.isInstancedMesh && o]) {
      if (item && !seen.has(item)) {
        item.dispose?.();
        seen.add(item);
      }
    }
  });
}
function addArchitecture(group, data, layout, env, layers) {
  const { box, buildings } = env;
  const masses = [],
    roofs = [];
  for (const { x, z, w, h, r, height } of buildings) {
    const place = (w, d, h, y) => new T.BoxGeometry(w, d, h).rotateY(r).translate(x, y, z);
    masses.push(place(w, height, h, height / 2));
    roofs.push(place(w - 0.6, 0.12, h - 0.6, height + 0.06));
    if (w > 7) roofs.push(place(w * 0.34, 0.7, h * 0.38, height + 0.4));
  }
  function add(parts, color) {
    if (!parts.length) return;
    const mesh = new T.Mesh(
      mergeGeometries(parts),
      new T.MeshStandardMaterial({ color, roughness: 0.96 }),
    );
    mesh.receiveShadow = mesh.castShadow = true;
    group.add(mesh);
    parts.forEach((p) => p.dispose());
  }
  add(masses, '#f8f9f7');
  add(roofs, '#eeefed');
  if (layers.roads && layout?.acces_adaptatifs?.length) {
    const posts = [],
      aprons = [];
    const pts2 = (ring) => ring.map(([x, y]) => new T.Vector2(x - box.cx, y - box.cy));
    for (const acc of layout.acces_adaptatifs) {
      for (const seg of lines(acc.seuil)) {
        for (const [sx, sy] of seg) {
          posts.push(new T.CylinderGeometry(0.16, 0.18, 0.9, 12).translate(sx - box.cx, 0.45, box.cy - sy));
        }
      }
      for (const [outer, ...holes] of shapes(acc.zone_manoeuvre)) {
        const sh = new T.Shape(pts2(outer));
        sh.holes = holes.map((h) => new T.Path(pts2(h)));
        aprons.push(new T.ExtrudeGeometry(sh, { depth: 0.03, bevelEnabled: false }).rotateX(-Math.PI / 2));
      }
    }
    add(posts, '#0891b2');
    add(aprons, '#d4a34a');
  }
  if (!layers.features) return;
  for (const { geometry, kind } of data.features || []) {
    const height = { mur: 1.5, poteau: 2.2, escalier: 0.48, exclusion: 0.11, ascenseur: 1.9 }[kind];
    if (!height) continue;
    const pts = (ring) => ring.map(([x, y]) => new T.Vector2(x - box.cx, y - box.cy));
    const parts = shapes(geometry).map(([outer, ...holes]) => {
      const shape = new T.Shape(pts(outer));
      shape.holes = holes.map((h) => new T.Path(pts(h)));
      return new T.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false }).rotateX(-Math.PI / 2);
    });
    add(parts, kind === 'poteau' ? '#c48055' : '#a2aaad');
  }
}
function model(data, layout, env, options) {
  const group = new T.Group(),
    { canvas, size, trees, cars } = env;
  const map = new T.CanvasTexture(canvas);
  map.colorSpace = T.SRGBColorSpace;
  map.anisotropy = 8;
  const plane = new T.PlaneGeometry(size, size).rotateX(-Math.PI / 2);
  group.add(new T.Mesh(plane, new T.MeshBasicMaterial({ map })));
  if (!options.technical) {
    const shadow = new T.Mesh(plane, new T.ShadowMaterial({ opacity: 0.18 }));
    shadow.position.y = 0.002;
    shadow.receiveShadow = true;
    group.add(shadow);
    addArchitecture(group, data, layout, env, options.layers);
    addProps(group, cars, trees);
  }
  return group;
}
// An orthographic canvas version for school computers with disabled WebGL.
function paintModel(ctx, env, yaw, pitch, scale, width, height, dx, dy) {
  const { size, canvas, trees, cars, buildings } = env;
  ctx.fillStyle = '#eef0ed';
  ctx.fillRect(0, 0, width, height);
  ctx.save();
  ctx.translate(width / 2 + dx, height / 2 + dy);
  ctx.scale(scale, scale * Math.sin(pitch));
  ctx.rotate(yaw);
  ctx.drawImage(canvas, -size / 2, -size / 2, size, size);
  const lift = (h) => [(-Math.sin(yaw) * h) / Math.tan(pitch), (-Math.cos(yaw) * h) / Math.tan(pitch)];
  function rectangle(x, z, w, h, r, y, color, shadow = 0, radius = 0.02) {
    const [u, v] = lift(y);
    ctx.save();
    ctx.translate(x + u, z + v);
    ctx.rotate(-r);
    if (shadow) {
      ctx.shadowBlur = shadow * scale;
      ctx.shadowColor = '#23313344';
      ctx.shadowOffsetX = scale * shadow;
      ctx.shadowOffsetY = scale * shadow * 0.75;
    }
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.roundRect(-w / 2, -h / 2, w, h, radius);
    ctx.fill();
    ctx.restore();
  }
  for (const { x, z, w, h, r, height } of buildings) {
    rectangle(x, z, w, h, r, 0, '#bec3c3', 1.5);
    for (let i = 0; i < height; i += 0.18) rectangle(x, z, w, h, r, i, '#cfd4d3');
    rectangle(x, z, w, h, r, height, '#fafbf9');
    rectangle(x, z, w - 0.52, h - 0.52, r, height, '#eff1f0');
  }
  for (const { x, z, width: w, length: l, yaw: r, color } of cars) {
    rectangle(x, z, w, l, r, 0, '#393f42', 0.4, 0.36);
    rectangle(x, z, w, l, r, 0.28, color, 0, 0.36);
    rectangle(x, z, w * 0.92, l * 0.64, r, 0.35, '#344352', 0, 0.32);
    rectangle(x, z, w * 0.81, l * 0.38, r, 0.55, color, 0, 0.27);
  }
  const random = seedGenerator();
  for (const { x, z, height: h } of trees) {
    dot(ctx, [x + 0.48, z + 0.38], h * 0.33, '#55664a33');
    const [u, v] = lift(h * 0.5),
      c = [x + u, z + v];
    dot(ctx, c, h * 0.31, '#698559');
    for (let i = 0; i < 26; i++) {
      const a = random() * TAU,
        d = random() * 0.245 * h;
      dot(
        ctx,
        offset(c, a, d),
        h * (0.06 + random() * 0.11),
        ['#789969', '#9fb879', '#90a978', '#a2bc86', '#84a374'][Math.floor(5 * random())],
      );
    }
  }
  ctx.restore();
}
export function preview(canvas, data, l, features = false, overlay = null) {
  const { width, height } = canvas,
    box = bbox(ringOf(data));
  const ctx = canvas.getContext('2d');
  ctx.save();
  ctx.clearRect(0, 0, width, height);
  const scale = 0.91 * Math.min(width / box.w, height / box.h);
  ctx.translate(width / 2, height / 2);
  ctx.scale(scale, -scale);
  ctx.translate(-box.cx, -box.cy);
  paint(ctx, data.plan.emprise, '#e0e8e0', '#5f8174', 1.45 / scale);
  if (l) {
    paint(ctx, l.voie, '#99a9b2');
    for (const acc of l.acces_adaptatifs || []) {
      if (acc.chemin_raccordement) paint(ctx, acc.chemin_raccordement, '#7aa6c2');
      if (acc.zone_manoeuvre) paint(ctx, acc.zone_manoeuvre, '#eab308aa');
      if (acc.seuil) paint(ctx, acc.seuil, '#0891b2', '#0891b2', 2.2 / scale);
    }
    for (const s of l.places)
      paint(
        ctx,
        s.geometrie,
        s.type === 'PMR' ? '#347ccf' : '#55a28c',
        '#ffffff',
        Math.max(0.08, 0.9 / scale),
      );
    paint(ctx, l.cheminement_pieton, '#e3ba77');
  }
  if (features)
    for (const feat of data.features || []) {
      if (feat.kind !== 'emprise')
        paint(
          ctx,
          feat.geometry,
          feat.inferred ? '#c8833d' : '#33484d',
          feat.inferred ? '#c8833d' : '#33484d',
          1.6 / scale,
        );
    }
  if (overlay?.selected) {
    paint(ctx, overlay.selected, '#2563eb66', '#ffffff', 8 / scale);
    paint(ctx, overlay.selected, null, '#1647bd', 4 / scale);
  }
  for (const mark of overlay?.markers || []) {
    const [symbol, color] = {
      correctes: ['✓', '#006350'],
      erronees: ['×', '#aa2424'],
      manquees: ['?', '#814406'],
    }[mark.statut];
    ctx.save();
    ctx.translate(mark.x, mark.y);
    ctx.scale(1 / scale, -1 / scale);
    dot(ctx, [0, 0], 20, '#ffffff');
    dot(ctx, [0, 0], 17, color);
    ctx.fillStyle = '#ffffff';
    ctx.font = 'bold 25px sans-serif';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillText(symbol, 0, 1);
    ctx.restore();
  }
  ctx.restore();
}
export class Viewer {
  constructor(canvas, update) {
    this.canvas = canvas;
    this.update = update;
    const gl = canvas.getContext('webgl2', {
      antialias: true,
      alpha: false,
      preserveDrawingBuffer: true,
    });
    if (gl) {
      const renderer = (this.renderer = new T.WebGLRenderer({ canvas, context: gl, antialias: true }));
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = T.PCFSoftShadowMap;
      renderer.shadowMap.autoUpdate = false;
      this.camera = new T.OrthographicCamera(-1, 1, 1, -1, 0.01, 1000);
      this.scene = new T.Scene();
      this.scene.background = new T.Color('#eff1ee');
      this.scene.add(new T.HemisphereLight(0xfffffe, 0xe5e9f0, 1.64));
      const sun = (this.sun = new T.DirectionalLight(0xfffcf4, 1.77));
      this.scene.add(sun);
      sun.castShadow = true;
      sun.shadow.mapSize.set(2048, 2048);
      sun.shadow.bias = -0.00018;
      sun.shadow.normalBias = 0.035;
    } else this.ctx = canvas.getContext('2d');
    new ResizeObserver(() => this.draw()).observe(canvas);
    canvas.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        this.zoom(Math.exp(-e.deltaY * 0.0013));
      },
      { passive: false },
    );
    canvas.addEventListener('contextmenu', (e) => e.preventDefault());
    this.tip = document.createElement('div');
    this.tip.className = 'place-tip';
    this.tip.hidden = true;
    canvas.parentNode.append(this.tip);
    const pointers = new Map();
    const distance = () => length(...pointers.values());
    canvas.onpointerdown = (e) => {
      this.start = [e.clientX, e.clientY];
      this.hideTip();
      canvas.setPointerCapture(e.pointerId);
      pointers.set(e.pointerId, [e.clientX, e.clientY]);
      this.pan = this.technical || e.button !== 0 || e.shiftKey;
      canvas.style.cursor = 'grabbing';
    };
    canvas.onpointerleave = () => this.hideTip();
    canvas.onpointerup = (e) => {
      if (this.start && length(this.start, [e.clientX, e.clientY]) < 4) this.inspect(e);
    };
    canvas.onlostpointercapture = (e) => {
      pointers.delete(e.pointerId);
      canvas.style.cursor = '';
    };
    canvas.onpointermove = (e) => {
      const last = pointers.get(e.pointerId);
      if (!last || !this.env) {
        if (!pointers.size && e.pointerType === 'mouse') this.inspect(e);
        return;
      }
      const dx = e.clientX - last[0],
        dy = e.clientY - last[1],
        d = pointers.size === 2 ? distance() : 0;
      pointers.set(e.pointerId, [e.clientX, e.clientY]);
      if (d > 0) this.zoom(distance() / d);
      else if (this.pan) {
        this.dx += dx;
        this.dy += dy;
      } else {
        this.yaw += dx * 0.006;
        this.pitch = clamp(this.pitch + dy * 0.005, 0.39, 1.569);
      }
      this.draw();
    };
    canvas.ondblclick = () => this.fit();
  }
  hideTip() {
    this.tip.hidden = true;
    if (this.canvas.style.cursor === 'pointer') this.canvas.style.cursor = '';
  }
  inspect(e) {
    if (!this.view || !this.layout || !this.layers.stalls) return;
    const { dx, dy, co, si, sp, scale, w, h } = this.view,
      box = this.env.box;
    const u = (e.offsetX - w / 2 - dx) / scale,
      v = (e.offsetY - h / 2 - dy) / scale / sp;
    const x = box.cx + u * co + v * si,
      y = box.cy + u * si - v * co;
    function hit(s) {
      const ring = s.geometrie.coordinates[0];
      let inside = false;
      for (let i = 1; i < ring.length; i++) {
        const [a, b] = ring[i - 1],
          [c, d] = ring[i];
        if (b > y !== d > y && x < a + ((c - a) * (y - b)) / (d - b)) inside = !inside;
      }
      return inside;
    }
    const index = this.layout.places.findIndex(hit);
    if (index < 0) {
      this.hideTip();
      return;
    }
    const place = this.layout.places[index],
      metres = (n) => Number(n).toLocaleString('fr-FR');
    this.tip.textContent =
      this.names[index] +
      '   ·   ' +
      metres(place.largeur_m) +
      ' × ' +
      metres(place.profondeur_m) +
      ' m   ·   ' +
      metres(place.angle) +
      '°';
    this.tip.hidden = false;
    this.canvas.style.cursor = 'pointer';
    this.tip.style.left =
      clamp(e.offsetX - this.tip.offsetWidth / 2, 6, w - this.tip.offsetWidth - 6) + 'px';
    this.tip.style.top = (e.offsetY < 95 ? e.offsetY + 18 : e.offsetY - 52) + 'px';
  }
  show(data, layout, options, reset = false) {
    reset = reset || this.technical !== options.technical || this.data !== data;
    this.data = data;
    this.technical = options.technical;
    this.layout = layout;
    this.layers = options.layers;
    this.names = layout ? labels(layout) : [];
    this.env = drawGround(data, layout, options);
    if (this.renderer) {
      if (this.group) {
        this.scene.remove(this.group);
        dispose(this.group);
      }
      const span = this.env.box.span;
      this.group = model(data, layout, this.env, options);
      this.scene.add(this.group);
      this.sun.position.set(-span, span * 1.48, -span * 0.64);
      Object.assign(this.sun.shadow.camera, {
        left: -span,
        right: span,
        top: span,
        bottom: -span,
        near: 0.1,
        far: span * 5,
      });
      this.sun.shadow.camera.updateProjectionMatrix();
      this.renderer.shadowMap.needsUpdate = true;
    }
    if (reset) this.fit();
    else this.draw();
  }
  zoom(factor) {
    this.magnify = clamp(this.magnify * factor, 0.52, 9);
    this.draw();
  }
  fit() {
    this.dx = this.dy = 0;
    this.magnify = 1;
    this.yaw = this.technical ? 0 : -0.245;
    this.pitch = this.technical ? Math.PI / 2 : 0.925;
    this.draw();
  }
  north() {
    this.yaw = 0;
    this.draw();
  }
  draw() {
    if (!this.env) return;
    const { clientWidth: w, clientHeight: h } = this.canvas;
    if (w < 1 || h < 1) return;
    const {
        yaw,
        pitch,
        env: { box },
      } = this,
      co = Math.cos(yaw),
      si = Math.sin(yaw),
      sp = Math.sin(pitch);
    const box2 = bbox(
      ringOf(this.data).map(([x, y]) => [
        (x - box.cx) * co + (y - box.cy) * si,
        ((x - box.cx) * si - (y - box.cy) * co) * sp,
      ]),
    );
    // Keep the drawing between the floating toolbar and the live statistics.
    const compact = w < 690,
      bottom = this.layout ? (compact ? 98 : 100) : 38,
      top = compact ? 68 : 73;
    const scale =
      Math.min((w - (compact ? 72 : w * 0.19)) / box2.w, Math.max(h * 0.45, h - bottom - top) / box2.h) *
      this.magnify;
    const dx = this.dx - box2.cx * scale - (compact ? 8 : 0),
      dy = this.dy - box2.cy * scale + (top - bottom) / 2;
    this.view = { dx, dy, co, si, sp, scale, w, h };
    this.hideTip();
    if (this.renderer) {
      const { camera, renderer } = this;
      renderer.setSize(w, h, false);
      Object.assign(camera, {
        left: (-w / 2 - dx) / scale,
        right: (w / 2 - dx) / scale,
        top: (h / 2 + dy) / scale,
        bottom: (-h / 2 + dy) / scale,
        far: box.span * 8 + 10,
      });
      camera.position.set(si * Math.cos(pitch), sp, co * Math.cos(pitch)).multiplyScalar(2.6 * box.span);
      camera.up.set(-si * sp, Math.cos(pitch), -co * sp);
      camera.lookAt(0, 0, 0);
      camera.updateProjectionMatrix();
      renderer.render(this.scene, camera);
    } else {
      const d = Math.min(window.devicePixelRatio || 1, 2);
      this.canvas.width = w * d;
      this.canvas.height = h * d;
      this.ctx.scale(d, d);
      paintModel(this.ctx, this.env, yaw, pitch, scale, w, h, dx, dy);
    }
    this.update(yaw, scale);
  }
}
