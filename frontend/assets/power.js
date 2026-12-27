import {diagram, diagramSize, estimate, example, sheets} from './schematic.js?v=20261224-speaker';

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const homeCaption = 'Select a wire for terminal details. Zoom in and drag to pan.';

export function setupPower({onView, onSelect}) {
  const panel = $('.power-flow');
  const source = $('[data-pack]');
  const fields = $$('[data-load]');
  const drawing = $('[data-drawing]');
  const viewport = $('.diagram-scroll');
  let narrow = false, routes, load, selected = -1, zoom = 1, view = 'model';

  function highlight(index) {
    selected = index;
    let active;
    for (const el of drawing.querySelectorAll('[data-power-wire]')) {
      const match = Number(el.dataset.powerWire) === selected;
      el.setAttribute('aria-pressed',String(match));
      if (match) active = el;
    }
    drawing.classList.toggle('tracing',!!active);
    $('[data-trace]').hidden = !active;
    $('[data-sheet-caption]').textContent = active?.getAttribute('aria-label') || homeCaption;
  }

  function resize() {
    if (view === 'model' || !viewport.clientWidth) return;
    const [w,h] = diagramSize(view,narrow);
    const ratio = w/h;
    const fit = Math.min(viewport.clientWidth,viewport.clientHeight * ratio);
    drawing.style.width = Math.floor(fit * zoom)+'px';
    $('[data-zoom=out]').disabled = zoom <= 1;
    $('[data-zoom=in]').disabled = zoom >= 5;
  }
  new ResizeObserver(()=>{
    const portrait = viewport.clientWidth > 0 && viewport.clientHeight > viewport.clientWidth && viewport.clientWidth <= 720;
    if (portrait!==narrow) {
      narrow=portrait;
      zoom=1;
      draw();
    } else resize();
  }).observe(viewport);
  function magnify(next, x=viewport.clientWidth/2, y=viewport.clientHeight/2) {
    const old = drawing.getBoundingClientRect(), bounds = viewport.getBoundingClientRect();
    if (!old.width || !old.height) return;
    const u = (bounds.left+x-old.left)/old.width, v = (bounds.top+y-old.top)/old.height;
    zoom = Math.max(1,Math.min(next,5));
    resize();
    viewport.scrollTo(drawing.offsetWidth*u-x,drawing.offsetHeight*v-y);
  }
  for (const b of $$('[data-zoom]')) {
    b.onclick = () => magnify({fit:1,in:zoom*1.4,out:zoom/1.4}[b.dataset.zoom]);
  }
  viewport.addEventListener('wheel', event => {
    if (event.ctrlKey || event.metaKey || matchMedia('(max-width:760px)').matches) return;
    event.preventDefault();
    const rect = viewport.getBoundingClientRect();
    magnify(zoom * Math.exp(-event.deltaY * .002),event.clientX-rect.left,event.clientY-rect.top);
  }, {passive:false});
  let drag;
  viewport.addEventListener('pointerdown',e=>{
    if (e.button || e.pointerType==='touch') return;
    drag = {x:e.clientX,y:e.clientY,left:viewport.scrollLeft,top:viewport.scrollTop};
  });
  viewport.addEventListener('pointermove',e=>{
    if (!drag || !(e.buttons & 1) || zoom===1) return;
    const dx = drag.x-e.clientX, dy = drag.y-e.clientY;
    if (Math.hypot(dx,dy)<4) return;
    viewport.setPointerCapture(e.pointerId);
    viewport.scrollTo(drag.left+dx,drag.top+dy);
  });
  viewport.addEventListener('pointerup',()=>drag=null);
  viewport.addEventListener('pointercancel',()=>drag=null);

  function draw() {
    if (!routes || view === 'model') return;
    drawing.innerHTML = diagram(view,routes,load,narrow);
    for (const el of drawing.querySelectorAll('[data-power-wire],[data-sheet-link]')) {
      el.setAttribute('role','button');
      el.setAttribute('tabindex','0');
      if (el.dataset.sheetLink) {
        el.setAttribute('aria-label','Open '+sheets[el.dataset.sheetLink].title);
        const marker = document.createElementNS('http://www.w3.org/2000/svg','text');
        if (el.firstElementChild.localName==='rect') {
          marker.setAttribute('x','58');
          marker.setAttribute('y','-30');
          marker.textContent = '↗';
          el.append(marker);
        }
      }
    }
    highlight(selected);
    resize();
  }

  function refresh() {
    const values = Object.fromEntries(fields.map(el=>[el.dataset.load,el.validity.valid ? el.valueAsNumber : NaN]));
    load = estimate(Number(source.value),values);
    const isExample = fields.every(el=>el.valueAsNumber===example[el.dataset.load]);
    $('[data-load-type]').textContent = isExample ? 'Example loads' : 'Your loads';
    $('[data-restore-loads]').disabled = isExample;
    $('[data-sheet-status]').textContent = (isExample ? 'Example' : 'Estimate') + ' · ' + load.packV.toFixed(1) + ' V pack · — unknown';
    const notes = [];
    if (fields.some(el=>!el.validity.valid)) notes.push('Use nonnegative loads and 0.01 to 100% efficiency.');
    if (!load.regulated) notes.push('Below the listed 7 V UBEC minimum. Pi, jaw and amplifier supply unknown.');
    if (load.packV > 7.4) notes.push('8.4 V reaches the servos, above the project’s listed 7.4 V limit.');
    if (load.output > 4) notes.push('Above the listed 4 A UBEC output.');
    if (load.bus > 6) notes.push('Above the listed 6 A servo port total.');
    $('[data-power-note]').textContent = notes.join(' ');
    draw();
  }
  function setLoads(values) {
    for (const el of fields) el.value = values[el.dataset.load] ?? '';
    refresh();
  }
  $('[data-restore-loads]').onclick = ()=>setLoads(example);
  $('[data-clear-loads]').onclick = ()=>setLoads({});
  panel.addEventListener('input',refresh);
  setLoads(example);

  function show(name) {
    if (!Object.hasOwn(sheets,name) && name!=='model') name='power';
    const model = name==='model';
    view = name;
    onView(view);
    document.body.dataset.sheet = view;
    $('.schematic').hidden = model;
    $('[data-model-controls]').hidden = !model;
    panel.hidden = model;
    $('[data-sheet-title]').textContent = model ? '3D wiring' : sheets[view].title;
    $('[data-sheet-hint]').textContent = model ? 'Select a board or servo to highlight its connections.' : sheets[view].hint;
    for (const b of $$('button[data-sheet]')) b.setAttribute('aria-pressed',String(b.dataset.sheet===view));
    zoom=1;
    draw();
    if (!model && selected>=0 && !drawing.querySelector('[aria-pressed=true]')) onSelect(-1);
  }
  for (const b of $$('button[data-sheet]')) b.onclick = ()=>show(b.dataset.sheet);
  $('[data-trace]').onclick = ()=>show('model');
  function activate(target) {
    const link = target.closest('[data-sheet-link]');
    if (link) return show(link.dataset.sheetLink);
    const lead = target.closest('[data-power-wire]');
    const index = lead ? Number(lead.dataset.powerWire) : -1;
    onSelect(index===selected ? -1 : index);
  }
  drawing.addEventListener('click',e=>activate(e.target));
  drawing.addEventListener('keydown',e=>{
    if (e.key==='Enter' || e.key===' ') {
      e.preventDefault();
      activate(e.target);
    }
  });
  return {
    show, highlight,
    attach(connections) {routes=connections; draw();},
    get view() {return view;},
    get selected() {return selected;},
  };
}
