/* nueva.js — "＋ Nueva ficha": agrega jugadores a la hoja lista_fichas y publica (vía Apps Script).
   La URL del Apps Script y si se pide PIN al entrar están en config_web.js. */
(() => {
  const CFG = window.CONFIG_WEB || {};
  const URL_API = (CFG.APPS_SCRIPT_URL || '').trim();
  if (!URL_API) return;                               // sin Apps Script configurado: no hay botón

  const $ = (id) => document.getElementById(id);
  const norm = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  const el = (tag, attrs = {}, txt) => {
    const e = document.createElement(tag);
    Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
    if (txt != null) e.textContent = txt;
    return e;
  };
  // Sección de la página: Varonil (docs/) o Femenil (docs/femenil/, que pone window.RAMA = 'femenil')
  const RAMA = window.RAMA === 'femenil' ? 'femenil' : 'varonil';
  // Temporada de esta página (docs/ = la actual; docs/25-26/ = 25-26…): las fichas nuevas son de esta temporada
  // y en la lista solo se ven las de esta temporada.
  const ACTUAL = (window.FICHAS && window.FICHAS.temporadaActual) || '26-27';
  const TEMP = (window.FICHAS && window.FICHAS.temporada) || ACTUAL;
  const deTemp = (fs) => (fs || []).filter((f) => (f.temporada || ACTUAL) === TEMP);
  // el estado de "publicando" es de cada sección; el PIN es el mismo para las dos
  const k_ = (k) => (k === 'pinFichas' || RAMA === 'varonil' ? k : `${k}_${RAMA}`);
  const guardar = (k, v) => { try { v == null ? sessionStorage.removeItem(k_(k)) : sessionStorage.setItem(k_(k), v); } catch (e) { /* sin storage */ } };
  const leer = (k) => { try { return sessionStorage.getItem(k_(k)); } catch (e) { return null; } };

  let pin = leer('pinFichas');

  // ------------------------------------------------------------------ API
  async function api(accion, datos = {}, intentos = 3) {
    let r;
    for (let k = 1; ; k++) {
      try {
        r = await fetch(URL_API, { method: 'POST', body: JSON.stringify({ accion, pin, rama: RAMA, temporada: TEMP, ...datos }) });
        if (r.ok) break;
        if (k >= intentos) throw new Error(`El servidor respondió ${r.status}`);
      } catch (e) {                      // "Failed to fetch": Google tardó o se cortó la conexión -> reintenta
        if (k >= intentos) throw new Error('No hubo respuesta del servidor (revisa tu internet e intenta de nuevo).');
      }
      await new Promise((ok) => setTimeout(ok, 1500 * k));
    }
    let j;
    try { j = await r.json(); } catch (e) { throw new Error('Respuesta inválida del servidor. Intenta de nuevo.'); }
    if (j.pin === false) { pin = null; guardar('pinFichas', null); }
    if (!j.ok) throw new Error(j.error || 'Error desconocido');
    return j;
  }

  // ------------------------------------------------------------------ PIN
  const dlgPin = $('dlgPin'), txtPin = $('txtPin'), msgPin = $('msgPin');
  function pedirPin(bloqueante = false) {
    return new Promise((resolve) => {
      txtPin.value = ''; msgPin.textContent = '';
      $('btnPinCancelar').style.display = bloqueante ? 'none' : '';
      dlgPin.showModal();
      setTimeout(() => txtPin.focus(), 50);
      const enviar = async (ev) => {
        ev.preventDefault();
        const v = txtPin.value.trim();
        if (!v) return;
        msgPin.textContent = 'Verificando…';
        pin = v;
        try {
          await api('verificar');
          guardar('pinFichas', pin);
          dlgPin.close(); limpiar(); resolve(true);
        } catch (e) { msgPin.textContent = e.message; txtPin.select(); }
      };
      const cancelar = (ev) => { if (bloqueante) { ev.preventDefault(); return; } limpiar(); dlgPin.close(); resolve(false); };
      const limpiar = () => {
        $('frmPin').removeEventListener('submit', enviar);
        $('btnPinCancelar').removeEventListener('click', cancelar);
        dlgPin.removeEventListener('cancel', cancelar);
      };
      $('frmPin').addEventListener('submit', enviar);
      $('btnPinCancelar').addEventListener('click', cancelar);
      dlgPin.addEventListener('cancel', cancelar);
    });
  }
  async function conPin() { return pin ? true : pedirPin(); }

  if (CFG.PIN_AL_ENTRAR && !pin) {
    document.body.classList.add('bloqueada');
    pedirPin(true).then(() => document.body.classList.remove('bloqueada'));
  }

  // ------------------------------------------------------------------ botón en el encabezado
  const btnNueva = el('button', { id: 'btnNueva', type: 'button', class: 'hdr' }, '＋ Nueva ficha');
  const meta = $('meta');
  const lugar = $('accionesSide');                     // arriba de la lista de jugadores
  if (lugar) lugar.append(btnNueva); else meta.parentNode.insertBefore(btnNueva, meta);

  // ------------------------------------------------------------------ opciones (ligas, IDs, Pumas)
  let OP = null;
  // Se vuelve a bajar CADA vez que se abre "Nueva ficha": así salen los jugadores/ligas nuevos de la base
  // sin recargar la página (si falla, se usa la que ya estaba cargada).
  let scriptOp = null, opVersion = '';
  function cargarOpciones() {
    return new Promise((resolve, reject) => {
      const s = el('script', { src: `data/opciones.js?v=${Date.now()}` });
      s.onload = () => {
        if (scriptOp) scriptOp.remove();
        scriptOp = s; OP = window.OPCIONES;
        OP ? resolve(OP) : reject(new Error('opciones vacías'));
      };
      s.onerror = () => (window.OPCIONES ? (OP = window.OPCIONES, resolve(OP))
        : reject(new Error('No hay data/opciones.js. Falta publicar una vez con la base de datos.')));
      document.head.appendChild(s);
    });
  }

  const dlg = $('dlgNueva'), frm = $('frmNueva'), msg = $('msgNueva');
  const selLiga = $('nLiga'), txtId = $('nId'), dl = $('nIds'), selPosN = $('nPos'), txtNom = $('nNombre');
  const txtC1 = $('nComp1'), txtC2 = $('nComp2'), selLC1 = $('nLigaC1'), selLC2 = $('nLigaC2');
  const idsComp = { 1: new Set(), 2: new Set() };
  const tbody = $('tblLista'), cuenta = $('nCuenta'), btnPub = $('btnPublicar'), estado = $('nEstado');
  let idsLiga = new Set(), filas = [], pendiente = false, editando = null;
  const btnAgregar = frm.querySelector('button[type=submit]');
  const btnCancelarEd = el('button', { type: 'button', style: 'display:none' }, 'Cancelar edición');
  btnAgregar.parentNode.insertBefore(btnCancelarEd, btnAgregar);
  // problemas de cada renglón en la última publicación (ID que no está en la liga, etc.)
  const AVISOS = (window.FICHAS || {}).avisosLista || {};
  const clave = (id, liga, pos) => [id, liga, pos].map((t) => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/[^\x00-\x7f]/g, '').toLowerCase().replace(/\s+/g, ' ').trim()).join('|');

  const opt = (v, t) => el('option', { value: v }, t ?? v);
  // "Comparar con": en una temporada anterior es SIEMPRE contra la temporada actual (plantilla actual de Pumas y
  // ligas actuales): OP.comp trae esas listas. En la temporada actual OP.comp no existe y se usa OP.
  const CP = () => (OP && OP.comp) || OP;

  function llenarSelects() {
    selLiga.replaceChildren(opt('', '— elige —'), ...OP.ligas.filter((l) => l !== OP.ligaRef).map((l) => opt(l)),
      ...(OP.ligaRef ? [opt(OP.ligaRef)] : []));
    selPosN.replaceChildren(opt('', '— elige —'), ...OP.posiciones.map((p) => opt(p)));
    const C = CP();
    [selLC1, selLC2].forEach((sel) => {
      sel.replaceChildren(...(C.ligaRef ? [opt(C.ligaRef)] : []), ...C.ligas.filter((l) => l !== C.ligaRef).map((l) => opt(l)));
      sel.value = C.ligaRef || C.ligas[0];
    });
    llenarComp(1); llenarComp(2);
  }

  // "Comparar con": cualquier jugador de la liga elegida. En la liga de referencia salen primero los de Pumas.
  function llenarComp(i) {
    const C = CP();
    const liga = (i === 1 ? selLC1 : selLC2).value;
    const js = C.jugadores[liga] || [];
    const veces = {};
    js.forEach(([n]) => { veces[n] = (veces[n] || 0) + 1; });
    const valor = ([n, e]) => (veces[n] > 1 ? `${n} (${e})` : n);
    let lista = js;
    if (liga === C.ligaRef && C.pumas.length) {
      const esPumas = new Set(C.pumas.map(([n]) => n));
      lista = [...js.filter(([n]) => esPumas.has(n)), ...js.filter(([n]) => !esPumas.has(n))];
    }
    const pos = Object.fromEntries(C.pumas.map(([n, p]) => [n, p]));
    idsComp[i] = new Set(lista.map(valor));
    $(i === 1 ? 'nIdsC1' : 'nIdsC2').replaceChildren(...lista.map((j) => opt(valor(j),
      liga === C.ligaRef && pos[j[0]] !== undefined ? `${j[1]} · ${pos[j[0]] || ''}` : j[1])));
  }
  selLC1.addEventListener('change', () => { txtC1.value = ''; llenarComp(1); });
  selLC2.addEventListener('change', () => { txtC2.value = ''; llenarComp(2); });
  const textoComp = (c, l) => (c ? c + (l && l !== CP().ligaRef ? ` (${l})` : '') : '');

  function llenarIds() {
    const js = (OP.jugadores[selLiga.value] || []);
    const veces = {};
    js.forEach(([n]) => { veces[n] = (veces[n] || 0) + 1; });
    idsLiga = new Set();
    dl.replaceChildren(...js.map(([n, e]) => {
      const v = veces[n] > 1 ? `${n} (${e})` : n;       // homónimos en la misma liga: se agrega el equipo
      idsLiga.add(v);
      return opt(v, e);
    }));
    txtId.placeholder = js.length ? `Escribe para buscar (${js.length} jugadores)` : 'Primero elige la liga';
  }

  // ------------------------------------------------------------------ lista actual
  function pintarFilas() {
    tbody.replaceChildren();
    filas.slice().reverse().forEach((f) => {             // la última agregada hasta arriba
      const tr = el('tr');
      const av = AVISOS[clave(f.id, f.liga, f.posicion)];
      if (av) { tr.className = 'conaviso'; tr.title = av.join('\n'); }
      if (editando && clave(editando.id, editando.liga, editando.posicion) === clave(f.id, f.liga, f.posicion)) tr.classList.add('editando');
      [(av ? '⚠ ' : '') + f.id, f.liga, f.posicion, [textoComp(f.comp1, f.ligac1), textoComp(f.comp2, f.ligac2)].filter(Boolean).join(', ')].forEach((t) => tr.appendChild(el('td', {}, t)));
      const td = el('td', { class: 'acc' });
      const bE = el('button', { type: 'button', title: 'Editar' }, '✎');
      const bX = el('button', { type: 'button', title: 'Quitar de la lista' }, '✕');
      bE.addEventListener('click', () => editar(f));
      bX.addEventListener('click', () => quitar(f));
      td.append(bE, bX); tr.appendChild(td);
      tbody.appendChild(tr);
      if (av) {                                       // explicación debajo del renglón
        const t2 = el('tr', { class: 'aviso' });
        t2.appendChild(el('td', { colspan: 5 }, `En la última publicación: ${av.join(' · ')}. Corrígelo con ✎ y vuelve a publicar.`));
        tbody.appendChild(t2);
      }
    });
    cuenta.textContent = '';                              // (sin conteo de fichas: satura la vista)
    botonPublicar();
    if (!filas.length) { const tr = el('tr'); tr.appendChild(el('td', { colspan: 5, class: 'vacio' }, 'La lista está vacía.')); tbody.appendChild(tr); }
  }

  async function cargarLista() {
    cuenta.textContent = 'Cargando lista…';
    try { const r = await api('lista'); filas = deTemp(r.filas); pendiente = !!r.pendiente; pintarFilas(); } catch (e) { cuenta.textContent = e.message; }
  }

  function editar(f) {
    editando = { id: f.id, liga: f.liga, posicion: f.posicion };
    selLiga.value = f.liga; llenarIds();
    txtId.value = f.id; selPosN.value = f.posicion; txtNom.value = f.nombre || '';
    selLC1.value = f.ligac1 || CP().ligaRef; llenarComp(1); txtC1.value = f.comp1 || '';
    selLC2.value = f.ligac2 || CP().ligaRef; llenarComp(2); txtC2.value = f.comp2 || '';
    msg.textContent = `Editando ${f.id}: corrige lo que sea (ID, liga, posición, nombre…) y da “Guardar cambios”.`;
    btnAgregar.textContent = '✔ Guardar cambios';
    btnCancelarEd.style.display = '';
    pintarFilas();
    txtId.focus();
  }

  function salirEdicion() {
    editando = null;
    btnAgregar.textContent = '＋ Agregar a la lista';
    btnCancelarEd.style.display = 'none';
    txtId.value = ''; txtNom.value = ''; txtC2.value = '';
    if (OP && selLC2.value !== CP().ligaRef) { selLC2.value = CP().ligaRef; llenarComp(2); }
    pintarFilas();
  }
  btnCancelarEd.addEventListener('click', () => { salirEdicion(); msg.textContent = ''; });

  async function quitar(f) {
    if (!confirm(`¿Quitar a ${f.id} (${f.posicion}) de la lista?\nSu ficha desaparece de la página en la próxima publicación.`)) return;
    try { filas = deTemp((await api('quitar', { id: f.id, liga: f.liga, posicion: f.posicion })).filas); pendiente = true; pintarFilas(); } catch (e) { alert(e.message); }
  }

  // ------------------------------------------------------------------ abrir
  btnNueva.addEventListener('click', async () => {
    if (btnNueva.classList.contains('ok')) { location.reload(); return; }   // "Ver fichas nuevas"
    if (!(await conPin())) return;
    try { await cargarOpciones(); } catch (e) { alert(e.message); return; }
    // si la base cambió desde la última vez, se rehacen las listas (conservando lo que ya estaba elegido)
    const v = JSON.stringify([OP.ligas, Object.values(OP.jugadores).reduce((a, l) => a + l.length, 0), OP.pumas.length,
      OP.comp ? Object.values(OP.comp.jugadores).reduce((a, l) => a + l.length, 0) : 0]);
    if (v !== opVersion) {
      const antes = { liga: selLiga.value, pos: selPosN.value, lc1: selLC1.value, lc2: selLC2.value };
      llenarSelects();
      if (antes.liga && OP.ligas.includes(antes.liga)) { selLiga.value = antes.liga; llenarIds(); }
      if (antes.pos) selPosN.value = antes.pos;
      if (antes.lc1 && CP().ligas.includes(antes.lc1)) { selLC1.value = antes.lc1; llenarComp(1); }
      if (antes.lc2 && CP().ligas.includes(antes.lc2)) { selLC2.value = antes.lc2; llenarComp(2); }
      opVersion = v;
    }
    dlg.showModal();
    cargarLista();
    if (!corriendo) revisarEstado(false);
  });
  $('btnCerrarNueva').addEventListener('click', () => dlg.close());
  selLiga.addEventListener('change', () => { txtId.value = ''; llenarIds(); });

  // ------------------------------------------------------------------ agregar
  frm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const d = {
      id: txtId.value.trim(), liga: selLiga.value, posicion: selPosN.value, nombre: txtNom.value.trim(),
      comp1: txtC1.value.trim(), comp2: txtC2.value.trim(), ligac1: selLC1.value, ligac2: selLC2.value,
    };
    if (editando) d.original = editando;               // se reemplaza ese renglón aunque cambie el ID
    if (!d.liga || !d.id || !d.posicion || !d.nombre || !d.comp1) { msg.textContent = 'Faltan campos obligatorios (*).'; return; }
    if (d.comp2 && d.comp2 === d.comp1 && d.ligac2 === d.ligac1) { msg.textContent = '“Comparar con 2” no puede ser el mismo que el 1.'; return; }
    for (const [i, c, l] of [[1, d.comp1, d.ligac1], [2, d.comp2, d.ligac2]]) {
      if (c && !idsComp[i].has(c) && !confirm(`“${c}” (comparar con ${i}) no aparece en ${l} de la base de datos.\n¿Guardarlo de todos modos?`)) return;
    }
    if (!idsLiga.has(d.id) && !confirm(`“${d.id}” no aparece en ${d.liga} de la base de datos que tiene la página.\n¿Agregarlo de todos modos?`)) return;
    msg.textContent = 'Guardando…';
    try {
      const r = await api('agregar', d);
      filas = deTemp(r.filas); pendiente = true;
      const eraEdicion = !!editando;
      salirEdicion();
      msg.textContent = `${eraEdicion || !r.nuevo ? 'Corregido' : 'Agregado'}: ${d.id}. Cuando termines, “Publicar fichas”.`;
      txtId.focus();
    } catch (e) { msg.textContent = e.message; }
  });

  // ------------------------------------------------------------------ publicar + estado
  // El estado se ve dentro de la ventana y en el botón del encabezado, así se puede cerrar la ventana
  // y seguir usando la página mientras GitHub genera las fichas.
  let timer = null, corriendo = false, esperaPagina = 0;
  let generadoAntes = leer('generadoAntes') || (window.FICHAS || {}).generado;
  const textoEstado = { queued: 'En cola…', in_progress: 'Generando fichas y radares…', waiting: 'En espera…', requested: 'En cola…', pending: 'En cola…' };

  // "Publicar fichas" = subir los cambios de la lista. "Actualizar datos" = volver a bajar TODO de Drive
  // (base de datos, fotos, mapas, radares, stats manuales) y rehacer las fichas, aunque la lista no cambie.
  // va en el encabezado (pantalla principal), junto a "＋ Nueva ficha"
  const btnAct = el('button', { type: 'button', id: 'btnActualizar', class: 'hdr hdr2', 'aria-label': 'Actualizar datos',
    title: 'Actualizar datos: vuelve a bajar la base de datos y todo lo de Drive, y rehace las fichas' }, '⟳');
  btnNueva.after(btnAct);
  const metaFecha = (window.FICHAS || {}).generado;
  if (metaFecha) btnAct.title = `Actualizar datos (datos del ${metaFecha}): vuelve a bajar la base de datos y todo lo de Drive.`;
  meta.remove();                                       // la fecha queda en el tooltip del botón

  function botonPublicar() {
    btnPub.disabled = !filas.length || !pendiente;       // nunca se bloquea por otra publicación: GitHub las pone en fila
    btnPub.textContent = '⬆ Publicar fichas';
    btnPub.title = !filas.length ? 'La lista está vacía' : (!pendiente ? 'No hay cambios en la lista. Para traer datos nuevos usa “Actualizar datos”.' : '');
    btnAct.disabled = false;
  }

  // El botón del encabezado es "＋ Nueva ficha"; solo cambia a "✓ Ver fichas nuevas" cuando ya se publicó.
  // (El avance de una publicación solo se ve dentro de la ventana; nunca dice "Publicando…" ni "Eliminando…".)
  function encabezado(clase, texto) {
    const ok = clase === 'ok';
    btnNueva.className = 'hdr' + (ok ? ' ok' : '');
    btnNueva.textContent = ok ? texto : '＋ Nueva ficha';
  }

  // Dentro de la ventana no se muestra ningún aviso de publicación (pedido): esa zona queda vacía.
  estado.hidden = true;
  function ponerEstado() {}

  async function revisarEstado(seguir = true) {
    try {
      const r = await api('estado');
      if (!r.run) { ponerEstado('', []); return; }
      const fecha = new Date(r.run.creado).toLocaleString('es-MX', { dateStyle: 'short', timeStyle: 'short' });
      if (r.run.status !== 'completed') {
        corriendo = true; botonPublicar();
        guardar('publicando', '1');
        ponerEstado('corre', [`${textoEstado[r.run.status] || r.run.status} (iniciada ${fecha})`]);
        encabezado('corre', textoCorre(leer('accionFichas')));
        programar(15000);
        return;
      }
      corriendo = false; botonPublicar();
      if (r.run.conclusion !== 'success') {
        guardar('publicando', null);
        ponerEstado('mal', [`La publicación del ${fecha} falló. `, el('a', { href: r.run.url, target: '_blank', rel: 'noopener' }, 'Ver detalle')]);
        encabezado('mal', '⚠ Falló la publicación');
        setTimeout(() => encabezado(), 20000);
        return;
      }
      if (!seguir) { ponerEstado('', [`Última publicación: ${fecha}`]); return; }
      // terminó bien: esperar a que GitHub Pages sirva la versión nueva
      const txt = await (await fetch(`data/fichas.js?ts=${Date.now()}`, { cache: 'no-store' })).text();
      const g = (txt.match(/"generado":"([^"]*)"/) || [])[1];
      if (g && g !== generadoAntes) {
        guardar('publicando', null); guardar('generadoAntes', null);
        if (g === (window.FICHAS || {}).generado) {          // esta pestaña ya tiene la versión nueva
          ponerEstado('ok', [`Listo, ya está publicada (${g}).`]);
          encabezado();
          return;
        }
        const b = el('button', { type: 'button', class: 'primary' }, 'Ver fichas nuevas');
        b.addEventListener('click', () => location.reload());
        ponerEstado('ok', [`Listo, ya está publicada (${g}). `, b]);
        encabezado('ok', '✓ Ver fichas nuevas');
        return;
      }
      esperaPagina += 1;
      if (esperaPagina > 8) {                                  // ≈2 min: GitHub Pages ya debió servir la versión nueva
        guardar('publicando', null);
        ponerEstado('', ['Terminó, pero esta sección no cambió (no había cambios, o sus fichas tienen un problema). ',
          el('a', { href: r.run.url, target: '_blank', rel: 'noopener' }, 'Ver reporte')]);
        encabezado();
        return;
      }
      ponerEstado('corre', ['Terminó. Esperando a que la página se actualice (≈1 min)…']);
      encabezado('corre', '⏳ Casi listo…');
      programar(15000);
    } catch (e) {
      // un error al consultar NO detiene la publicación (corre en GitHub): se sigue revisando
      if (corriendo || leer('publicando')) {
        ponerEstado('corre', ['Sin respuesta del servidor; reintentando… (la publicación sigue corriendo)']);
        programar(20000);
      } else {
        ponerEstado('mal', [e.message]);
      }
    }
  }
  function programar(ms) { clearTimeout(timer); timer = setTimeout(() => revisarEstado(true), ms); }

  async function lanzar(accion) {
    if (!(await conPin())) return;
    const msgConf = accion === 'publicar'
      ? `¿Publicar las ${filas.length} fichas de la lista?`
      : '¿Actualizar datos? Se vuelve a bajar todo de Drive y se rehacen las fichas.';
    if (!confirm(msgConf)) return;
    corriendo = true; botonPublicar();
    ponerEstado('corre', ['Enviando…']);
    try {
      try {
        await api(accion, {}, 1);               // sin reintentos: podría mandarse dos veces
      } catch (e) {
        if (!/respuesta del servidor/.test(e.message)) throw e;
        // se cortó la conexión: quizá sí se mandó. Se revisa en GitHub antes de dar error.
        await new Promise((ok) => setTimeout(ok, 4000));
        const r = await api('estado');
        if (!r.run || r.run.status === 'completed') throw e;
      }
      pendiente = false; pintarFilas();
      enCola(accion);
    } catch (e) { corriendo = false; botonPublicar(); alert(e.message); }   // no se pudo mandar: sí se avisa
  }
  const textoCorre = (accion) => ({ publicar: '⏳ Publicando…', actualizar: '⏳ Actualizando…', eliminar: '⏳ Eliminando…' })[accion] || '⏳ Publicando…';
  function enCola(accion) {
    generadoAntes = (window.FICHAS || {}).generado; esperaPagina = 0;
    guardar('publicando', '1'); guardar('generadoAntes', generadoAntes); guardar('accionFichas', accion);
    ponerEstado('corre', ['En cola… (puedes cerrar esta ventana)']);
    encabezado('corre', textoCorre(accion));
    programar(12000);
  }

  // ------------------------------------------------------------------ eliminar ficha (botón "🗑 Eliminar ficha" de app.js)
  // Sin PIN y en segundo plano (app.js ya pidió confirmación y la quitó de la página). Lista: se borra su renglón.
  // Excel: se anota en la pestaña "Eliminadas". En los dos casos se publica solo. Devuelve una promesa.
  function eliminar(j) {
    return guardarPublico('eliminar', { jugador: j.nombreExcel, equipo: j.equipo || '', posicion: j.posicion,
      liga: j.liga || '', nombre: j.nombre || '', fila: j.fila || null });
  }
  // Foto, mapa y video permanentes: se mandan en segundo plano, SIN PIN y sin avisos (el Apps Script los guarda
  // en el Drive de la sección y publica solo). Devuelve una promesa; si falla, la página solo lo anota en la caja.
  async function guardarPublico(accion, datos) {
    for (let k = 1; ; k++) {
      try {
        const r = await fetch(URL_API, { method: 'POST', body: JSON.stringify({ accion, rama: RAMA, temporada: TEMP, ...datos }) });
        const j = await r.json();
        if (!j.ok) throw new Error(j.error || 'Error desconocido');
        return j;
      } catch (e) {
        if (k >= 3) throw e;
        await new Promise((ok) => setTimeout(ok, 2000 * k));
      }
    }
  }

  window.Fichas = { eliminar, guardarPublico };

  // Fichas eliminadas que GitHub todavía no quita de la página: se ocultan al momento para todos.
  // Si Google no responde, la página sigue normal.
  (async () => {
    try {
      const r = await fetch(`${URL_API}?accion=eliminadas&rama=${RAMA}&ts=${Date.now()}`);
      const j = await r.json();
      if (j.ok && window.FichasApp) window.FichasApp.ocultarEliminadas(j.eliminadas);
    } catch (e) { /* sin conexión con Google: no se oculta nada */ }
  })();
  const btnEl = $('btnEliminar');
  if (btnEl) btnEl.hidden = false;
  btnPub.addEventListener('click', () => { if (filas.length && pendiente) lanzar('publicar'); });
  btnAct.addEventListener('click', () => lanzar('actualizar'));

  // Si se recargó la página o se volvió a ella mientras publicaba, se sigue mostrando el avance
  if (pin && leer('publicando')) revisarEstado(true);
})();
