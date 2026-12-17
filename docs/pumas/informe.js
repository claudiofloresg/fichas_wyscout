/* =============================================================================
   informe.js — Ficha gráfica (PDF horizontal 16:9) con pdf-lib
   Todo el diseño (colores, medidas, textos) está en DISENO_INFORME.
   Unidades: puntos. Página = carta horizontal 792 x 612 pt (11 x 8.5 in), lista para imprimir.
   Coordenadas: x desde la izquierda, y desde ARRIBA.
   ========================================================================== */
const DISENO_INFORME = {
  pagina: { w: 792, h: 612 },          // carta horizontal
  fondo: 'assets/fondo_carta.jpg',
  colores: {
    navy: '#0C2A4E', gold: '#B08A4E', ink: '#0C2A4E', soft: '#5A6470', faint: '#8B93A0', avatar: '#BFC4CA',
  },

  credito: { texto: 'Inteligencia Deportiva Pumas', x: 758, y: 28 },   // esquina sup. derecha, centrado arriba de la línea azul
  foto: { x: 32, w: 94, h: 118 },                 // se centra en vertical con el bloque de nombre + datos
  // tamNombre = nombre del jugador; tamEtiqueta / tamValor = 'Posición' / 'Delantero'
  // tamNombre = tamaño máximo del nombre (encabezado de la sección; se achica para caber en un renglón)
  datos: { x: 138, y: 76, centrar: true, sepNombre: 14, w: 152, columnaValor: 62, renglon: 15, tamEquipo: 11, tamNombre: 16, tamEtiqueta: 7.8, tamValor: 9 },
  mapa: { x: 316, y: 104, w: 160, h: 128 },   // centrado en la página (x + w/2 = 396) y en vertical entre la línea azul y los radares
  // botón de video (debajo del mapa): solo sale si el jugador tiene link en nombres.xlsx (columna VIDEO)
  video: { texto: 'VER VIDEO', lugar: 'foto', y: 214, debajoFoto: 16 },   // lugar: 'foto' (debajo de la foto) o 'mapa' (debajo del mapa, a la altura y)
  // tamEtiqueta / tamAbajo = tamaño del texto de la etiqueta y del número chico
  // sin título; y = arriba de la tabla. espacio = distancia número grande -> chico -> etiqueta;
  // interlineado = entre renglones de la etiqueta
  // la tabla se centra en vertical entre y y yFin
  // la tabla se centra entre y y yFin; altoRenglon = separación entre renglones (más chico = más juntas)
  estadisticas: { x: 500, y: 40, w: 264, yFin: 300, altoRenglon: 64, tamEtiqueta: 7, tamAbajo: 7, espacio: 10, interlineado: 8.4 },
  // radares (imágenes, 1 a 4): se reparten a lo largo de la ficha
  radares: {
    titulo: 'RADARES DE RENDIMIENTO', yTitulo: 300, tamTitulo: 9,
    y: 320, yFin: 560,            // alto disponible para las imágenes
    x0: 26, x1: 766,              // ancho disponible
    sep: 6,                       // separación mínima entre radares
  },
  // portada (primera hoja de cada jugador)
  portada: {
    logo: null, logoAlto: 118,                            // logo: null = sin escudo; 'assets/logo.png' lo pone sobre la línea de arriba
    tamNombre: 40, espaciado: 0.32,                       // el nombre se centra en el recuadro; espaciado entre letras
    texto: 'Inteligencia Deportiva', tamTexto: 9,        // misma letra y espaciado que el nombre, más chica; centrado sobre la línea de abajo
    marco: { x: 116, w: 560, h: 300, separacion: 16 },    // el recuadro se centra en vertical entre las líneas azules
    yArriba: 36.3, yAbajo: 569.5,                             // líneas azules del fondo
  },
  yPie: 589,            // pie de página (debajo de la línea azul)
  fuente: '',          // texto del pie (vacío = sin pie)
};

const Informe = (() => {
  const { rgb, StandardFonts, PDFDocument, BlendMode, PDFName, PDFString } = PDFLib;
  const D = DISENO_INFORME;
  const P = D.pagina;

  const hex = (h) => {
    const n = parseInt(h.slice(1), 16);
    return rgb(((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255);
  };
  const C = Object.fromEntries(Object.entries(D.colores).map(([k, v]) => [k, hex(v)]));

  // ------------------------------------------------------------------ recursos
  const cacheBytes = new Map();
  async function bytes(url) {
    if (!url) return null;
    if (!cacheBytes.has(url)) {
      cacheBytes.set(url, fetch(url).then(r => (r.ok ? r.arrayBuffer() : null)).catch(() => null));
    }
    return cacheBytes.get(url);
  }

  async function embed(doc, b) {
    if (!b) return null;
    try { return await doc.embedPng(b); } catch (e) { /* no es png */ }
    try { return await doc.embedJpg(b); } catch (e) { return null; }
  }

  async function nuevoDoc() {
    const doc = await PDFDocument.create();
    doc.setTitle('Ficha de jugador — Pumas UNAM');
    doc.setAuthor('Inteligencia Deportiva Pumas');
    doc.setCreator('Fichas Wyscout — Inteligencia Deportiva Pumas');
    const f = {
      reg: await doc.embedFont(StandardFonts.Helvetica),
      bold: await doc.embedFont(StandardFonts.HelveticaBold),
      ital: await doc.embedFont(StandardFonts.HelveticaOblique),
    };
    const fondo = await embed(doc, await bytes(D.fondo));
    return { doc, f, fondo, imgs: new Map() };
  }

  async function img(ctx, url) {
    if (!url) return null;
    if (!ctx.imgs.has(url)) ctx.imgs.set(url, await embed(ctx.doc, await bytes(url)));
    return ctx.imgs.get(url);
  }

  // ------------------------------------------------------------------ texto seguro (WinAnsi)
  const okChar = new Map();
  // letras que no se descomponen en letra + acento: se transliteran (Đurđević -> Djurdjevic)
  const TRANSLIT = { 'Đ': 'Dj', 'đ': 'dj', 'Ł': 'L', 'ł': 'l', 'Ħ': 'H', 'ħ': 'h', 'ı': 'i', 'Ŧ': 'T', 'ŧ': 't' };
  function limpio(font, s) {
    s = String(s ?? '');
    let out = '';
    for (const ch of s) {
      if (!okChar.has(ch)) {
        try { font.widthOfTextAtSize(ch, 10); okChar.set(ch, ch); }
        catch (e) {
          const base = TRANSLIT[ch] || ch.normalize('NFD').replace(/[̀-ͯ]/g, '');
          let ok = '';
          try { font.widthOfTextAtSize(base, 10); ok = base; } catch (e2) { ok = ''; }
          okChar.set(ch, ok);
        }
      }
      out += okChar.get(ch);
    }
    return out;
  }

  // ------------------------------------------------------------------ primitivas (y desde arriba)
  function mk(page, ctx) {
    const Y = (y) => P.h - y;
    const ancho = (s, font, size) => font.widthOfTextAtSize(limpio(font, s), size);
    const t = (s, x, y, o = {}) => {
      const font = o.font || ctx.f.reg;
      let size = o.size || 9;
      s = limpio(font, s);
      if (o.maxW) {
        while (size > (o.minSize || 6) && font.widthOfTextAtSize(s, size) > o.maxW) size -= 0.25;
        if (font.widthOfTextAtSize(s, size) > o.maxW) {
          while (s.length > 1 && font.widthOfTextAtSize(s + '…', size) > o.maxW) s = s.slice(0, -1);
          s += '…';
        }
      }
      const w = font.widthOfTextAtSize(s, size);
      const xx = o.align === 'right' ? x - w : o.align === 'center' ? x - w / 2 : x;
      page.drawText(s, { x: xx, y: Y(y), size, font, color: o.color || C.ink, opacity: o.opacity });
      return w;
    };
    const path = (d, o = {}) => page.drawSvgPath(d, { x: 0, y: P.h, color: o.color, borderColor: o.border, borderWidth: o.border ? (o.bw || 1) : 0 });
    const circ = (cx, cy, rr, o = {}) => page.drawCircle({ x: cx, y: Y(cy), size: rr, color: o.color });
    // imagen centrada dentro de una caja (sin deformar)
    const imagen = (im, x, y, w, h, o = {}) => {
      const s = Math.min(w / im.width, h / im.height);
      const iw = im.width * s, ih = im.height * s;
      const ix = x + (w - iw) / 2;
      const iy = o.abajo ? y + h - ih : o.arriba ? y : y + (h - ih) / 2;
      page.drawImage(im, { x: ix, y: Y(iy + ih), width: iw, height: ih, blendMode: o.blend });
      return { x: ix, y: iy, w: iw, h: ih };
    };
    return { t, path, circ, ancho, imagen };
  }

  const f2 = (n) => Math.round(n * 100) / 100;
  // parte un texto en renglones que quepan en maxW (máximo 2; el resto se encoge)
  function renglones(g, s, font, size, maxW) {
    if (g.ancho(s, font, size) <= maxW || !s.includes(' ')) return [s];
    const p = s.split(' ');
    let mejor = [s], peor = 1e9;
    for (let k = 1; k < p.length; k++) {
      const a = p.slice(0, k).join(' '), b = p.slice(k).join(' ');
      const w = Math.max(g.ancho(a, font, size), g.ancho(b, font, size));
      if (w < peor) { peor = w; mejor = [a, b]; }
    }
    return mejor;
  }

  // ------------------------------------------------------------------ silueta gris (sin foto)
  function silueta(g, x, y, w, h) {
    const col = C.avatar;
    const s = Math.min(w, h * 0.8);
    const x0 = x + (w - s) / 2, base = y + h;
    g.circ(x0 + s / 2, base - s * 0.86, s * 0.21, { color: col });
    g.path(`M${f2(x0 + s * 0.08)},${f2(base)} V${f2(base - s * 0.2)} ` +
      `C${f2(x0 + s * 0.08)},${f2(base - s * 0.5)} ${f2(x0 + s * 0.28)},${f2(base - s * 0.58)} ${f2(x0 + s * 0.5)},${f2(base - s * 0.58)} ` +
      `C${f2(x0 + s * 0.72)},${f2(base - s * 0.58)} ${f2(x0 + s * 0.92)},${f2(base - s * 0.5)} ${f2(x0 + s * 0.92)},${f2(base - s * 0.2)} ` +
      `V${f2(base)} Z`, { color: col });
  }

  // ------------------------------------------------------------------ página
  async function pagina(ctx, jug, meta) {
    const page = ctx.doc.addPage([P.w, P.h]);
    const g = mk(page, ctx);
    const { t } = g;
    const { f } = ctx;
    if (ctx.fondo) page.drawImage(ctx.fondo, { x: 0, y: 0, width: P.w, height: P.h });

    // ---------- botón de video (link clicable en el PDF), centrado en (cxv, yv)
    const botonVideo = (cxv, yv) => {
      const V = { ...D.video, y: yv };
      const ts = 8, tw = g.ancho(V.texto, f.bold, ts);
      const ic = 13, gap = 6, bw = ic + gap + tw + 16, bh = 19;
      const bx = cxv - bw / 2, by = V.y - bh / 2;
      g.path(`M${f2(bx + 4)},${f2(by)} H${f2(bx + bw - 4)} Q${f2(bx + bw)},${f2(by)} ${f2(bx + bw)},${f2(by + 4)} V${f2(by + bh - 4)} Q${f2(bx + bw)},${f2(by + bh)} ${f2(bx + bw - 4)},${f2(by + bh)} H${f2(bx + 4)} Q${f2(bx)},${f2(by + bh)} ${f2(bx)},${f2(by + bh - 4)} V${f2(by + 4)} Q${f2(bx)},${f2(by)} ${f2(bx + 4)},${f2(by)} Z`, { border: C.gold, bw: 1.1 });
      // ícono "play": círculo dorado con triángulo blanco
      const icx = bx + 8 + ic / 2, icy = V.y;
      g.circ(icx, icy, ic / 2, { color: C.gold });
      g.path(`M${f2(icx - 2.2)},${f2(icy - 3.4)} L${f2(icx + 3.6)},${f2(icy)} L${f2(icx - 2.2)},${f2(icy + 3.4)} Z`, { color: rgb(1, 1, 1) });
      t(V.texto, icx + ic / 2 + gap, V.y + ts * 0.36, { font: f.bold, size: ts, color: C.navy });
      // zona clicable
      const annot = ctx.doc.context.obj({
        Type: 'Annot', Subtype: 'Link', Rect: [bx, P.h - (by + bh), bx + bw, P.h - by], Border: [0, 0, 0],
        A: { Type: 'Action', S: 'URI', URI: PDFString.of(jug.video) },
      });
      page.node.addAnnot(ctx.doc.context.register(annot));
    };

    // ---------- crédito (arriba a la derecha)
    t(D.credito.texto, D.credito.x, D.credito.y, { font: f.bold, size: 7.5, color: C.navy, align: 'right' });

    // ---------- nombre, equipo y datos generales (a un costado de la foto)
    const Dt = D.datos, F = D.foto, Es0 = D.estadisticas;
    // nombre = encabezado de toda la sección (de la foto al final de los datos), en un renglón
    const secX0 = F.x, secX1 = Dt.x + Dt.w, secW = secX1 - secX0;
    const nombre = (jug.nombre || '').toUpperCase();
    let size = Dt.tamNombre;
    while (size > 9 && g.ancho(nombre, f.bold, size) > secW) size -= 0.25;
    // debajo: foto a la izquierda; equipo + datos a la derecha (centrados entre sí)
    const nDatos = (jug.datos || []).length;
    const altoLiga = jug.lineaLiga ? Dt.tamEtiqueta + 6 : 0;          // renglón "Liga · País · Temporada"
    const altoDatos = Dt.tamEquipo * 0.75 + Dt.tamEquipo * 0.45 + 8 + altoLiga + Math.max(0, nDatos - 1) * Dt.renglon + 2;
    const altoVideo = (jug.video && D.video.lugar === 'foto') ? D.video.debajoFoto + 10 : 0;
    const altoCuerpo = Math.max(altoDatos, F.h + altoVideo);
    const altoTotal = size * 0.75 + Dt.sepNombre + altoCuerpo;
    const yTop = Dt.centrar ? (Es0.y + Es0.yFin) / 2 - altoTotal / 2 : Dt.y - size * 0.75;
    t(nombre, (secX0 + secX1) / 2, yTop + size * 0.75, { font: f.bold, size, color: C.navy, align: 'center' });
    const yCuerpo = yTop + size * 0.75 + Dt.sepNombre;

    // equipo + datos generales
    let y = yCuerpo + (altoCuerpo - altoDatos) / 2 + Dt.tamEquipo * 0.75;
    t(jug.equipoTemp || jug.equipo || '', Dt.x, y, { font: f.bold, size: Dt.tamEquipo, color: C.gold, maxW: Dt.w });   // equipo de esa temporada
    y += Dt.tamEquipo * 0.45 + 8;
    if (jug.lineaLiga) {                                                // Liga · País · Temporada
      t(jug.lineaLiga, Dt.x, y, { font: f.bold, size: Dt.tamEtiqueta + 0.5, color: C.navy, maxW: Dt.w });
      y += altoLiga;
    }
    y += Dt.tamEtiqueta * 0.75 + 4;
    (jug.datos || []).forEach(([lab, val]) => {
      t(lab, Dt.x, y, { size: Dt.tamEtiqueta, color: C.soft });
      t(val || '–', Dt.x + Dt.columnaValor, y, { font: f.bold, size: Dt.tamValor, color: C.ink, maxW: Dt.w - Dt.columnaValor });
      y += Dt.renglon;
    });

    // foto (sin recuadro) + botón de video debajo
    const fy = yCuerpo + (altoCuerpo - F.h - altoVideo) / 2;
    const foto = await img(ctx, jug.foto);
    if (foto) g.imagen(foto, F.x, fy, F.w, F.h, { abajo: true, blend: BlendMode.Multiply });
    else silueta(g, F.x, fy, F.w, F.h);
    if (jug.video && D.video.lugar === 'foto') botonVideo(F.x + F.w / 2, fy + F.h + D.video.debajoFoto);

    // ---------- mapa de calor
    const M = D.mapa;
    t('MAPA DE CALOR', M.x + M.w / 2, M.y + 7, { font: f.bold, size: 7.5, color: C.navy, align: 'center' });
    const my = M.y + 14, mh = M.h - 14;
    const mapa = await img(ctx, jug.mapa);
    if (mapa) g.imagen(mapa, M.x, my, M.w, mh);
    else t('Sin mapa de calor', M.x + M.w / 2, my + mh / 2, { font: f.ital, size: 8.5, color: C.faint, align: 'center' });

    if (jug.video && D.video.lugar !== 'foto') botonVideo(M.x + M.w / 2, D.video.y);

    // ---------- estadísticas (sin recuadro): arriba número grande, abajo número chico, etiqueta
    const Es = D.estadisticas;
    const datos = jug.stats || [];
    if (datos.length) {
      const nc = datos.length <= 16 ? 4 : 5, cw = Es.w / nc;
      const nf = Math.ceil(datos.length / nc);
      const rh = Math.min(Es.altoRenglon || 1e9, (Es.yFin - Es.y) / nf);
      const y0 = Es.y + ((Es.yFin - Es.y) - rh * nf) / 2;          // bloque centrado en su espacio
      const big = Math.min(19, rh * 0.4);
      datos.forEach(([lab, arriba, abajo], k) => {
        const xc = Es.x + cw * (k % nc) + cw / 2;
        // alto del bloque (número grande + chico + 2 renglones de etiqueta), centrado en su renglón
        const altoBloque = big * 0.72 + 2 * Es.espacio + Es.interlineado + 2;
        let yy = y0 + Math.floor(k / nc) * rh + (rh - altoBloque) / 2 + big * 0.72;
        t(arriba, xc, yy, { font: f.bold, size: big, color: C.gold, align: 'center', maxW: cw - 4, minSize: 9 });
        yy += Es.espacio;
        // el renglón del número chico se reserva siempre: así todas las etiquetas quedan alineadas
        if (abajo != null) t(abajo, xc, yy, { font: f.bold, size: Es.tamAbajo, color: C.navy, align: 'center' });
        yy += Es.espacio;
        renglones(g, lab, f.reg, Es.tamEtiqueta, cw - 4).forEach((s) => {
          t(s, xc, yy, { size: Es.tamEtiqueta, color: C.soft, align: 'center', maxW: cw - 3, minSize: 5 });
          yy += Es.interlineado;
        });
      });
    } else {
      t(`Sin catálogo de estadísticas para "${jug.posicion}".`, Es.x + Es.w / 2, Es.y + 60,
        { font: f.ital, size: 8.5, color: C.faint, align: 'center' });
    }

    // ---------- radares (imágenes): título único, 1 a 4 centrados
    const R = D.radares;
    t(R.titulo, P.w / 2, R.yTitulo, { font: f.bold, size: R.tamTitulo, color: C.navy, align: 'center' });
    const ims = [];
    for (const u of (jug.radares || [])) { const im = await img(ctx, u); if (im) ims.push(im); }
    if (ims.length) {
      // el ancho de la ficha se reparte en partes iguales; cada radar va al centro de su parte
      const n = ims.length, h = R.yFin - R.y;
      const slot = (R.x1 - R.x0) / n;
      ims.forEach((im, k) => g.imagen(im, R.x0 + k * slot + R.sep / 2, R.y, slot - R.sep, h, { arriba: true }));
    } else {
      if (jug.radaresMsg) t(jug.radaresMsg, P.w / 2, (R.y + R.yFin) / 2, { font: f.ital, size: 8.5, color: C.faint, align: 'center' });
      else t('Sin radares', P.w / 2, (R.y + R.yFin) / 2, { font: f.ital, size: 8.5, color: C.faint, align: 'center' });
    }

    // ---------- pie de página (debajo de la línea azul)
    if (D.fuente) t(D.fuente, 30, D.yPie, { size: 6.4, color: C.faint, maxW: 300 });
  }

  // ------------------------------------------------------------------ portada
  async function portada(ctx, jug) {
    const page = ctx.doc.addPage([P.w, P.h]);
    const g = mk(page, ctx);
    const { f } = ctx;
    const Po = D.portada;
    const Y = (y) => P.h - y;
    if (ctx.fondo) page.drawImage(ctx.fondo, { x: 0, y: 0, width: P.w, height: P.h });

    // recuadro dorado centrado en vertical entre las líneas azules del fondo
    const Mc = Po.marco, oro = C.gold, th = 1.1;
    const ln = (x1, y1, x2, y2) => page.drawLine({ start: { x: x1, y: Y(y1) }, end: { x: x2, y: Y(y2) }, thickness: th, color: oro });
    const cx = P.w / 2, x0 = Mc.x, x1 = Mc.x + Mc.w;
    const y0 = (Po.yArriba + Po.yAbajo) / 2 - Mc.h / 2, y1 = y0 + Mc.h;

    // escudo opcional, centrado sobre la línea de arriba (la línea se corta a sus lados)
    const logo = Po.logo ? await img(ctx, Po.logo) : null;
    const lh = Po.logoAlto, lw = logo ? logo.width * lh / logo.height : 0;
    if (logo) {
      page.drawImage(logo, { x: cx - lw / 2, y: Y(y0 + lh / 2), width: lw, height: lh });
      ln(x0, y0, cx - lw / 2 - Mc.separacion, y0); ln(cx + lw / 2 + Mc.separacion, y0, x1, y0);
    } else ln(x0, y0, x1, y0);                                              // arriba completa
    ln(x0, y0, x0, y1); ln(x1, y0, x1, y1);                                 // lados

    // "Inteligencia Deportiva" centrado sobre la línea de abajo (la línea se corta a sus lados)
    // texto con letras espaciadas, igual que el nombre (misma fuente y proporción de espaciado)
    const espaciado = (s, size) => {
      s = limpio(f.bold, s);
      const w = [...s].reduce((a, ch) => a + f.bold.widthOfTextAtSize(ch, size), 0) + Po.espaciado * size * (s.length - 1);
      return { s, w };
    };
    const txt = espaciado(Po.texto, Po.tamTexto), tw = txt.w;
    let xt = cx - tw / 2;
    for (const ch of txt.s) {
      page.drawText(ch, { x: xt, y: Y(y1 + Po.tamTexto * 0.36), size: Po.tamTexto, font: f.bold, color: C.navy });
      xt += f.bold.widthOfTextAtSize(ch, Po.tamTexto) + Po.espaciado * Po.tamTexto;
    }
    ln(x0, y1, cx - tw / 2 - Mc.separacion, y1); ln(cx + tw / 2 + Mc.separacion, y1, x1, y1);

    // nombre corto (primer nombre + apellido) con letras espaciadas, centrado en el recuadro
    const nombre = limpio(f.bold, jug.nombrePortada || jug.nombre || '');
    let size = Po.tamNombre;
    const anchoNombre = (s) => [...nombre].reduce((a, ch) => a + f.bold.widthOfTextAtSize(ch, s), 0)
      + Po.espaciado * s * (nombre.length - 1);
    while (size > 16 && anchoNombre(size) > Mc.w - 40) size -= 1;
    let x = cx - anchoNombre(size) / 2;
    const sub = jug.subtitulo ? espaciado(jug.subtitulo, Po.tamNombre * 0.4) : null;   // opcional (portada general)
    const yNombre = (y0 + y1) / 2 + size * 0.36 - (sub ? Po.tamNombre * 0.35 : 0);
    for (const ch of nombre) {
      page.drawText(ch, { x, y: Y(yNombre), size, font: f.bold, color: C.navy });
      x += f.bold.widthOfTextAtSize(ch, size) + Po.espaciado * size;
    }
    if (sub) {
      const ts = Po.tamNombre * 0.4;
      let xs = cx - sub.w / 2;
      for (const ch of sub.s) {
        page.drawText(ch, { x: xs, y: Y(yNombre + ts * 2.2), size: ts, font: f.bold, color: C.gold });
        xs += f.bold.widthOfTextAtSize(ch, ts) + Po.espaciado * ts;
      }
    }
  }

  // portadaGeneral (texto): UNA portada al inicio con ese título en vez de una por jugador (apartado Pumas)
  async function generar(jugadores, meta, conPortada = true, portadaGeneral = null, subtitulo = null) {
    const ctx = await nuevoDoc();
    if (conPortada && portadaGeneral) await portada(ctx, { nombrePortada: portadaGeneral, subtitulo });
    for (const j of jugadores) {
      if (conPortada && !portadaGeneral) await portada(ctx, j);
      await pagina(ctx, j, meta);
    }
    return ctx.doc.save();
  }

  /** Baja de antemano las imágenes de un jugador (y el fondo) para que su vista previa salga rápido. */
  function precargar(jug) {
    bytes(D.fondo);
    if (!jug) return;
    [jug.foto, jug.mapa, ...(jug.radares || [])].forEach((u) => { if (u) bytes(u); });
  }

  return { generar, precargar };
})();
