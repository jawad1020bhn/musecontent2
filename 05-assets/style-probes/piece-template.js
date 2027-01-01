(() => {
  'use strict';
  const M = window.MotionMath;
  const VARIANT = '__VARIANT__';
  const KIND = '__KIND__';
  const EXERCISE = '__EXERCISE__';
  const ACCENT = '#65f2c2';
  const INK = '#eef5f2';
  const MUTED = '#91a8ae';
  const BODY = '#263b45';
  const BG = '#0b1218';
  const ARABIC = 'Noto Sans Arabic';
  const ARCHIVO = 'Archivo';
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const out = u => 1 - Math.pow(1 - clamp(u), 3);
  const inOut = u => { u = clamp(u); return u * u * (3 - 2 * u); };
  const font = (size, weight = 700, family = ARCHIVO) => `${weight} ${Math.round(size)}px "${family}"`;

  function text(ctx, value, x, y, size, family, color, align = 'left', maxWidth = 900, alpha = 1) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.fillStyle = color;
    ctx.textAlign = align;
    ctx.direction = family === ARABIC ? 'rtl' : 'ltr';
    let actual = size;
    ctx.font = font(actual, family === ARABIC ? 700 : 800, family);
    while (ctx.measureText(value).width > maxWidth && actual > 34) {
      actual -= 2;
      ctx.font = font(actual, family === ARABIC ? 700 : 800, family);
    }
    ctx.fillText(value, x, y);
    ctx.restore();
    return actual;
  }

  function background(b, l, t, variant) {
    b.fillStyle = BG; b.fillRect(0, 0, 1080, 1920);
    const gx = variant === 'B' ? 220 : 820, gy = variant === 'C' ? 420 : 760;
    const glow = b.createRadialGradient(gx, gy, 0, gx, gy, 1050);
    glow.addColorStop(0, 'rgba(76,116,130,.24)');
    glow.addColorStop(.48, 'rgba(28,54,65,.13)');
    glow.addColorStop(1, 'rgba(11,18,24,0)');
    b.fillStyle = glow; b.fillRect(0, 0, 1080, 1920);
    b.save(); b.globalAlpha = .16; b.strokeStyle = '#58717b'; b.lineWidth = 1;
    for (let x = -200; x < 1280; x += 120) { b.beginPath(); b.moveTo(x, 0); b.lineTo(x + 420, 1920); b.stroke(); }
    for (let y = 120; y < 1920; y += 160) { b.beginPath(); b.moveTo(0, y); b.lineTo(1080, y - 170); b.stroke(); }
    b.restore();
    b.save();
    for (let i = 0; i < 95; i++) {
      const x = (i * 137.31 + 41) % 1080, y = (i * 83.17 + 29) % 1920;
      b.fillStyle = i % 3 ? 'rgba(180,210,214,.055)' : 'rgba(101,242,194,.045)';
      b.fillRect(x, y, 2 + (i % 4), 2 + (i % 3));
    }
    b.restore();
    const light = l.createRadialGradient(gx, gy, 0, gx, gy, 780);
    light.addColorStop(0, 'rgba(123,183,195,.10)'); light.addColorStop(1, 'rgba(123,183,195,0)');
    l.fillStyle = light; l.fillRect(0, 0, 1080, 1920);
  }

  function spine(ctx, points, progress = 1, width = 10) {
    if (progress <= 0) return;
    ctx.save(); ctx.strokeStyle = ACCENT; ctx.lineWidth = width; ctx.lineCap = 'round'; ctx.lineJoin = 'round';
    ctx.shadowColor = ACCENT; ctx.shadowBlur = 24;
    ctx.beginPath(); ctx.moveTo(points[0][0], points[0][1]);
    const count = Math.max(1, Math.floor((points.length - 1) * clamp(progress)));
    for (let i = 1; i <= count; i++) ctx.lineTo(points[i][0], points[i][1]);
    ctx.stroke(); ctx.restore();
  }

  function dumbbell(ctx, x, y, angle = 0, scale = 1, color = INK) {
    ctx.save(); ctx.translate(x, y); ctx.rotate(angle); ctx.scale(scale, scale);
    ctx.fillStyle = color; ctx.strokeStyle = color; ctx.lineWidth = 8; ctx.lineCap = 'round';
    ctx.fillRect(-70, -10, 140, 20);
    for (const side of [-1, 1]) {
      ctx.fillRect(side * 82 - 15, -42, 30, 84);
      ctx.fillRect(side * 112 - 10, -30, 20, 60);
    }
    ctx.restore();
  }

  function silhouette(b, l, cx, cy, scale, flip, progress, t) {
    b.save(); b.translate(cx, cy); b.scale(flip * scale, scale);
    b.fillStyle = BODY; b.strokeStyle = '#58717b'; b.lineWidth = 4; b.lineCap = 'round'; b.lineJoin = 'round';
    // Side-profile head, forward neck and rounded upper back.
    b.beginPath(); b.arc(-34, -485, 82, 0, Math.PI * 2); b.fill(); b.stroke();
    b.beginPath(); b.moveTo(-105, -505); b.lineTo(-142, -480); b.lineTo(-103, -463); b.closePath(); b.fill();
    b.strokeStyle = BODY; b.lineWidth = 54; b.beginPath(); b.moveTo(-12, -420); b.lineTo(38, -328); b.stroke();
    b.fillStyle = BODY;
    b.beginPath(); b.moveTo(22, -350); b.quadraticCurveTo(122, -352, 142, -242);
    b.quadraticCurveTo(154, -90, 112, 74); b.quadraticCurveTo(92, 188, 38, 260);
    b.lineTo(-86, 224); b.quadraticCurveTo(-126, 40, -106, -174); b.quadraticCurveTo(-96, -302, 22, -350); b.closePath(); b.fill();
    b.strokeStyle = BODY; b.lineWidth = 48; b.beginPath(); b.moveTo(86, -262); b.lineTo(10, 10); b.lineTo(-38, 206); b.stroke();
    b.lineWidth = 58; b.beginPath(); b.moveTo(12, 218); b.lineTo(-34, 574); b.stroke();
    b.beginPath(); b.moveTo(72, 218); b.lineTo(126, 574); b.stroke();
    b.restore();
    // The correction line is the only accent in the picture.
    l.save(); l.translate(cx, cy); l.scale(flip * scale, scale);
    spine(l, [[-5,-430],[40,-340],[92,-230],[112,-90],[82,70],[38,220]], progress, 11);
    l.restore();
    // A restrained scan arc gives the lab world depth without adding UI chrome.
    b.save(); b.globalAlpha = .22; b.strokeStyle = MUTED; b.lineWidth = 2;
    b.beginPath(); b.arc(cx, cy - 40, 390 * scale, -1.1, 1.1); b.stroke(); b.restore();
  }

  function figure(b, l, exercise, phase, cx, cy, scale = 1) {
    const p = Math.sin(phase * Math.PI * 2) * .5 + .5;
    b.save(); b.translate(cx, cy); b.scale(scale, scale); b.lineCap = 'round'; b.lineJoin = 'round';
    l.save(); l.translate(cx, cy); l.scale(scale, scale);
    b.strokeStyle = '#b8cbd0'; b.fillStyle = '#b8cbd0'; b.lineWidth = 24;
    let handA = [0, 0], handB = [0, 0], angleA = 0, angleB = 0;
    if (exercise === 'row') {
      b.beginPath(); b.moveTo(-170,-40); b.lineTo(130,-40); b.stroke();
      b.beginPath(); b.arc(-218,-62, 42, 0, Math.PI * 2); b.fill();
      b.lineWidth = 20; b.beginPath(); b.moveTo(-120,-30); b.lineTo(-230,150); b.lineTo(-300,300); b.stroke();
      b.beginPath(); b.moveTo(80,-40); b.lineTo(110,90); b.lineTo(70,160); b.stroke();
      handA = [70, 160 + p * 70]; handB = [-300,300]; angleA = -.2 + p * .5;
      dumbbell(b, handA[0], handA[1], angleA, .72);
      spine(l, [[-150,-70],[-40,-85],[80,-70],[130,-40]], 1, 8);
    } else if (exercise === 'rdl') {
      b.beginPath(); b.moveTo(-40,-230); b.lineTo(80,40); b.lineTo(20,260); b.stroke();
      b.beginPath(); b.arc(-70,-270, 42, 0, Math.PI * 2); b.fill();
      b.lineWidth = 22; b.beginPath(); b.moveTo(60,20); b.lineTo(130,190); b.lineTo(130,250 + p * 70); b.stroke();
      b.beginPath(); b.moveTo(20,250); b.lineTo(-100,440); b.stroke(); b.beginPath(); b.moveTo(20,250); b.lineTo(150,440); b.stroke();
      handA = [130,250 + p * 70]; handB = [-100,440]; angleA = .1;
      dumbbell(b, handA[0], handA[1], angleA, .72);
      spine(l, [[-55,-210],[10,-80],[80,40],[20,250]], 1, 8);
    } else if (exercise === 'y') {
      b.beginPath(); b.moveTo(0,-180); b.lineTo(0,170); b.stroke();
      b.beginPath(); b.arc(0,-230, 42, 0, Math.PI * 2); b.fill();
      b.lineWidth = 20; b.beginPath(); b.moveTo(-10,-140); b.lineTo(-170,-300 - p * 50); b.stroke();
      b.beginPath(); b.moveTo(10,-140); b.lineTo(170,-300 - p * 50); b.stroke();
      b.beginPath(); b.moveTo(0,170); b.lineTo(-100,420); b.stroke(); b.beginPath(); b.moveTo(0,170); b.lineTo(100,420); b.stroke();
      handA = [-170,-300 - p * 50]; handB = [170,-300 - p * 50];
      dumbbell(b, handA[0], handA[1], -.5, .58); dumbbell(b, handB[0], handB[1], .5, .58);
      spine(l, [[0,-170],[0,-40],[0,100],[0,170]], 1, 8);
    } else if (exercise === 'hip') {
      b.beginPath(); b.moveTo(-160,100); b.lineTo(100,100); b.lineTo(180,-80); b.stroke();
      b.beginPath(); b.arc(130,-120, 42, 0, Math.PI * 2); b.fill();
      b.lineWidth = 22; b.beginPath(); b.moveTo(-80,100); b.lineTo(-180,300); b.stroke(); b.beginPath(); b.moveTo(80,100); b.lineTo(180,300); b.stroke();
      b.beginPath(); b.moveTo(100,80); b.lineTo(160,180); b.stroke(); handA = [160,180 + p * 60]; handB = [-180,300];
      dumbbell(b, handA[0], handA[1], .2, .68); spine(l, [[-140,80],[-20,80],[100,100],[180,-80]], 1, 8);
    } else {
      b.beginPath(); b.moveTo(0,-180); b.lineTo(0,130); b.stroke(); b.beginPath(); b.arc(0,-230, 42, 0, Math.PI * 2); b.fill();
      b.lineWidth = 20; b.beginPath(); b.moveTo(-10,-120); b.lineTo(-140,20); b.lineTo(-220,-80); b.stroke();
      b.beginPath(); b.moveTo(10,-120); b.lineTo(140,20); b.lineTo(220,-80); b.stroke();
      b.beginPath(); b.moveTo(0,130); b.lineTo(-100,330); b.stroke(); b.beginPath(); b.moveTo(0,130); b.lineTo(100,330); b.stroke();
      handA = [-220,-80]; handB = [220,-80]; dumbbell(b, handA[0], handA[1], -.4, .55); dumbbell(b, handB[0], handB[1], .4, .55);
      spine(l, [[0,-170],[0,-40],[0,100],[0,130]], 1, 8);
    }
    l.restore(); b.restore();
  }

  window.Stage.run({
    fonts: ['800 90px "Archivo"', '700 80px "Noto Sans Arabic"'],
    background: BG,
    shutter: 270,
    lightGain: 2.4,
    finish: {bloomMode: 'halo', strength: .32, halation: .9, toneMap: 'shoulder', vignette: .18, grain: .018},
    state(t, env) {
      const enter = out((t - .08) / .72);
      return {t, enter, phase: t * .55, track: [[env.W * .5, env.H * .45], [env.W * .5 + 90 * enter, env.H * .45]]};
    },
    draw(s, {base: b, light: l, top}, env) {
      const {W, H} = env;
      background(b, l, s.t, VARIANT);
      const enter = s.enter;
      if (KIND === 'hook') {
        const scale = (VARIANT === 'C' ? 1.18 : 1.12) * (1.16 - .16 * enter);
        const cx = VARIANT === 'A' ? 650 : VARIANT === 'B' ? 300 : 540;
        const cy = 1170;
        silhouette(b, l, cx, cy, scale, VARIANT === 'B' ? -1 : 1, clamp((s.t - .25) / .85), s.t);
        if (VARIANT === 'A') {
          text(top, 'ظهرك منحني؟', 960, 400, 96, ARABIC, INK, 'right', 650, enter);
          text(top, '12 أسبوعاً بالدمبل', 960, 540, 70, ARABIC, ACCENT, 'right', 650, enter);
        } else if (VARIANT === 'B') {
          text(top, 'ظهرك منحني؟', 960, 400, 96, ARABIC, INK, 'right', 650, enter);
          text(top, '12 أسبوعاً بالدمبل', 960, 540, 70, ARABIC, ACCENT, 'right', 650, enter);
        } else {
          text(top, 'ظهرك منحني؟', 540, 400, 96, ARABIC, INK, 'center', 930, enter);
          text(top, '12 أسبوعاً بالدمبل', 540, 540, 70, ARABIC, ACCENT, 'center', 930, enter);
        }
      } else {
        const names = {row: 'Chest-Supported Row', rdl: 'Romanian Deadlift', y: 'Prone Y Raise', hip: 'Hip Thrust', bug: 'Dead Bug'};
        const exercise = EXERCISE || (VARIANT === 'A' ? 'row' : VARIANT === 'B' ? 'rdl' : 'y');
        const scale = VARIANT === 'B' ? 1.12 : VARIANT === 'C' ? .95 : 1.0;
        const cx = VARIANT === 'B' ? 650 : 540;
        figure(b, l, exercise, s.phase, cx, VARIANT === 'C' ? 790 : 830, scale);
        const name = names[exercise];
        if (VARIANT === 'B') text(top, name, 540, 360, 72, ARCHIVO, INK, 'center', 930, enter);
        else text(top, name, 540, 1400, VARIANT === 'A' ? 66 : 72, ARCHIVO, INK, 'center', 930, enter);
      }
    },
  });
})();
