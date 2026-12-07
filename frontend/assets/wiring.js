/* Wiring explorer. Geometry shares the viewer's bundled Three.js instance.
 * World coordinates are mm. Routes are illustrative and end at case/envelope
 * centers; no connector position or collision clearance is claimed here.
 * V5 layout with the Open Duck Mini v2 parts: Pi + bus adapter in the head (UART), 2S pack in the rear casing,
 * servos straight from the switched pack via a torso hub, UBEC on the torso deck for the Pi.
 */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const COLORS = {positive: '#bf352a', ground: '#303a42', data: '#157367', usb: '#7751ad', sda:'#197eb5', scl:'#b57a13', sense:'#9b652d', bus:'#b0407a'};
const html = (s) => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function buildWiringRoutes(placement, motorData) {
  const components = new Map(placement.components.map(c=>[c.id,c]));
  const routes = [];
  const point = id => {
    const c = components.get(id);
    if (!c) throw new Error(`placement.json has no component "${id}"`);
    return c.center_mm.slice();
  };
  const at = p => typeof p === 'string' ? point(p) : p;
  function add(name, from, to, signal, detail, options={}) {
    const a = at(from), b = at(to);
    const offset = options.offset || 0;
    const shift = p => [p[0], p[1], p[2] + offset];
    const points = options.via
      ? [a, ...options.via.map(shift), b]
      : [a, [Math.min(a[0],b[0])-7-offset,a[1],a[2]], [Math.min(a[0],b[0])-7-offset,b[1],b[2]], b];
    routes.push({name,signal,detail,points,color:COLORS[signal],family:options.family || (['positive','ground'].includes(signal)?'power':'signal')});
  }
  // Schematic waypoints (assembly mm): the wire channel in front of the pack, the casing front-plate opening,
  // the torso deck, and the neck (behind the neck servos) up into the head.
  const CHANNEL_TOP = [-40.5, 150, 0], CHANNEL_MID = [-40.5, 126, 0], PLATE_IN = [-31, 126, 0];
  const RISER = [-14, 150, 0], DECK = [-14, 162, 0];
  const NECK = [[4, 172, -8], [17, 182, -8], [18, 240, -8], [13, 298, -8], [12, 306, -23], [21, 313, -22]];
  const neckUp = (...below) => [...below, ...NECK];
  const neckDown = (...above) => [...NECK.slice().reverse(), ...above];

  // ---- power: pack, charger, fuse, switch, hub, UBEC
  add('2S cells → BMS','battery','bms','positive','Two matched 18650 cells in series (2S1P): 7.2 V nominal, 8.4 V full, 6.0 V empty. Wire B−, the midpoint (BM) and B+ exactly as the BMS diagram shows; this line stands for those three wires.');
  add('USB-C charger → BMS P+/P−','charger','bms','positive','2S version of your USB-C charger: 5 V USB-C in, 8.4 V CC/CV out, soldered to the BMS P+/P− (common-port BMS). The 4S board would charge to 16.8 V; do not use it on this pack. Charge with the robot switched off.');
  add('BMS P+ → main fuse','bms','main_fuse','positive','Protected P+ (18 AWG silicone) runs down the wire channel in front of the pack and through the casing front-plate opening (y 124–128) into the torso, to an inline mini-blade fuse. Rate the fuse at or below the BMS continuous rating and the wire rating, for example 10 A.',{via:[CHANNEL_TOP,CHANNEL_MID,PLATE_IN]});
  add('Fuse → power-switch module','main_fuse','main_disconnect','positive','Fused P+ into the power-switch module, which switches the whole robot. Rated at least 10 A at 8.4 V. It must switch the + side: every ground here goes straight to P−, so a module that switches − would leave the robot on.');
  add('Button contacts → switch control','power_button','main_disconnect','sense','The 16 mm button’s contacts (3 A) only drive the module’s control input. Momentary button: use a push-on/push-off (soft-latching) module. Latching button: a MOSFET switch module. Thin wires up the pack channel with the BMS leads.',{via:[[-40.5,84,3],[-40.5,126,3],[-31,126,3]]});
  add('Switched rail → button LED','main_disconnect','power_button','positive','LED + from the switched rail through a series resistor (start with 330 Ω; the LED is rated for 5 V and the rail reaches 8.4 V), LED − to the switch module’s GND (the same ground as P−). Check the current with a meter.',{via:[[-31,128,-4],[-40.5,128,-4],[-40.5,84,-4]]});
  add('BMS P− → common ground','bms','main_disconnect','ground','P− is the single ground for the whole robot: switch module, hub, UBEC, both neck pairs, adapter, Pi and IMU all return to it.',{via:[[-40.5,150,4],[-40.5,126,4],[-31,126,4]],offset:0});
  add('Switched 2S → bus hub +','main_disconnect','leg_bus_hub','positive','Switched 2S (6.0–8.4 V, 18 AWG) straight to the hub between the hip-yaw servos, as on Open Duck Mini v2: the servos see the pack voltage. Feetech lists 6–7.4 V for the STS3215 C001, and a full pack is 8.4 V. The hub joins V+, GND and DATA of the neck chain and both leg chains, so no servo current goes through the adapter (rated 5 A).',{via:[[-12,140,-10],[-4,136,-10]]});
  add('Ground → bus hub','main_disconnect','leg_bus_hub','ground','P− to the hub GND, sized like the positive lead.',{via:[[-12,140,-10],[-4,136,-10]],offset:3});
  add('Switched 2S → UBEC','main_disconnect','ubec','positive','Switched 2S up to your Open Duck’s UBEC, flat on the torso deck under the top opening. Set its jumper to 5 V. Listings give a 7 V minimum input, so near empty the Pi may shut off, as on Open Duck.',{via:[RISER,DECK]});
  add('Ground → UBEC','main_disconnect','ubec','ground','UBEC input GND to P−, alongside the positive lead.',{via:[RISER,DECK],offset:3});
  add('Switched 2S ↑ neck → adapter terminal +','main_disconnect',[21,316,-14],'positive','A thin pair (22 AWG silicone) up the neck behind the neck servos, with a service loop at each neck joint, into the adapter’s screw terminal DC+. It powers the adapter’s logic (Waveshare: 5–8.4 V input and 2S are fine). Wire the terminal before closing the head: the roof sits 1.4 mm above it.',{via:neckUp(RISER,DECK)});
  add('P− ↑ neck → adapter terminal −','main_disconnect',[21,316,-14],'ground','Return of the neck pair into the adapter’s DC− terminal. This is also the adapter’s ground reference.',{via:neckUp(RISER,DECK),offset:3});
  const UBEC_UP = [[-2,170,-8], ...NECK, [40,318,-24]];
  add('UBEC 5 V ↑ neck → Pi pin 2','ubec','pi_zero2w','positive','The UBEC’s 5 V on its own thin pair (22 AWG silicone) up the neck beside the adapter pair, soldered to GPIO pin 2 (5 V). Measure 5.0–5.25 V before connecting: GPIO pins 2 and 4 are the Pi’s 5 V rail itself, with nothing in front of them. There is no room for Dupont housings under the roof.',{via:UBEC_UP,offset:6});
  add('UBEC GND ↑ neck → Pi pin 6','ubec','pi_zero2w','ground','Return of the UBEC pair, soldered to GPIO pin 6 (GND).',{via:UBEC_UP,offset:9});

  // ---- signals
  add('Pi pin 8 TXD → adapter TX','pi_zero2w','servo_adapter','data','UART from GPIO14 to the adapter’s TX/RX/GND header, jumper caps on A (UART). Waveshare’s wiring page says connect TX–TX and RX–RX; if the servos don’t answer, swap the two. Enable the UART (raspi-config: no serial login shell, serial port on) and add dtoverlay=miniuart-bt, so the full UART runs GPIO14/15 at the servos’ 1 Mbit/s and Bluetooth stays on, on the slower mini UART, for your Xbox controller. Point the Open Duck runtime at /dev/serial0 instead of /dev/ttyACM0. Solder the header wires: the roof is about 2 mm above the header.',{via:[[48,318,10],[16,318,10]]});
  add('Pi pin 10 RXD ← adapter RX','pi_zero2w','servo_adapter','data','UART into GPIO15 from the adapter header’s RX pin (same-name wiring per Waveshare). Waveshare doesn’t state the header’s logic level: power the adapter on its own and measure its TX and RX pins to GND; both must read 3.3 V or less before you connect them to the Pi.',{via:[[48,318,13],[16,318,13]]});
  add('Pi pin 14 GND → adapter GND','pi_zero2w','servo_adapter','ground','UART ground to the header’s GND pin.',{via:[[48,318,16],[16,318,16]],family:'signal'});
  const imuChip = components.get('imu')?.short_label || 'IMU';
  const imuAddr = imuChip === 'BNO085' ? '0x4A' : '0x28';
  for (const [label,pin,signal,offset] of [['3.3 V',1,'positive',0],['GND',9,'ground',2],['SDA',3,'sda',4],['SCL',5,'scl',6]])
    add(`Pi pin ${pin} → ${imuChip} ${label}`,'pi_zero2w','imu',signal,`Pi physical pin ${pin} → ${imuChip} ${label==='3.3 V'?'VIN':label}, as on Open Duck, through the neck harness (about 35 cm, 26 AWG; twist SDA and SCL each with a ground). Address ${imuAddr}. Keep the I2C settings that work on your Open Duck, and check for read errors before using it for balance. The IMU sits on the rigid casing front, inside the torso, with its pin row at the top: solder the wires to the pads, because there is no room in front for Dupont plugs.`,{via:neckDown([-26,154,0]),offset,family:'signal'});
  add('Pi CSI → camera','pi_zero2w','camera','data','Zero-compatible 22-pin CSI ribbon from the Pi’s short edge to the camera. Both are in the head; keep the ribbon clear of the roof posts.');
  add('Pi I2S → optional audio amplifier','pi_zero2w','audio_amp','data','Optional: GPIO18 BCLK, GPIO19 LRCLK, GPIO21 DIN plus GND to an I2S amplifier, powered from 5 V. Speaker on the amplifier outputs, never directly on GPIO.');
  add('Optional amplifier → speaker','audio_amp','speaker','data','Speaker across the amplifier outputs; match impedance and power rating.');

  // ---- servo bus: adapter → head/neck chain → hub → both legs. Each segment is a standard 3-wire servo cable
  // (V+, GND, DATA) except the first, which carries DATA and GND only.
  const motors = motorData.motors;
  const byId = new Map(motors.map(m=>[m.motor_id,m]));
  const motorPoint = id => {
    const m = byId.get(id);
    if (!m) throw new Error(`motor_routes.json has no motor ${id}`);
    return m.case_center_world_mm.slice();
  };
  const joint = id => byId.get(id).joint.replaceAll('_',' ');
  const hop = (a, b, dz=4) => [[a[0]-12,a[1]+6,a[2]+dz],[b[0]-12,b[1]+6,b[2]+dz]];
  const neckChain = [33,32,31,30];
  add(`Adapter port 1 → ID ${neckChain[0]} DATA`,'servo_adapter',motorPoint(neckChain[0]),'bus',`Adapter port 1 to the ${joint(neckChain[0])} servo (ID ${neckChain[0]}). Remove the V+ wire from this one cable, so no servo current runs through the adapter (rated 5 A) or its thin neck pair: the servos get their power from the hub. DATA and GND stay connected. Factory bus speed 1 Mbit/s.`,{family:'motors',via:[[5,304,8],[-9,294,12]]});
  for (let i=1;i<neckChain.length;i++) {
    const a=motorPoint(neckChain[i-1]), b=motorPoint(neckChain[i]);
    add(`ID ${neckChain[i-1]} → ID ${neckChain[i]} DATA`,a,b,'bus',`Servo cable down the neck to the ${joint(neckChain[i])} servo (ID ${neckChain[i]}). V+ and GND here come up from the hub, so the head servos are powered from the hub at pack voltage. Leave a service loop at each joint.`,{family:'motors',via:hop(a,b,-4)});
  }
  add(`ID ${neckChain.at(-1)} → bus hub`,motorPoint(neckChain.at(-1)),'leg_bus_hub','bus',`From the ${joint(neckChain.at(-1))} servo’s second socket to the hub’s neck socket (V+, GND, DATA). The hub feeds the switched 2S up the neck chain and passes DATA on to both legs.`,{family:'motors',via:[[18,172,2],[4,165,-12],[-2,145,-12]]});
  for (const [chain,side] of [[[10,11,12,13,14],1],[[20,21,22,23,24],-1]]) {
    let prev=point('leg_bus_hub'), prevName='Bus hub';
    for (const id of chain) {
      const b=motorPoint(id);
      const via = prevName==='Bus hub' ? [[-2,136,side*8],[-6,140,side*14]] : hop(prev,b,side*4);
      add(`${prevName} → ID ${id} DATA`,prev,b,'bus',`Servo cable to the ${joint(id)} servo (ID ${id}): V+, GND and DATA. ${prevName==='Bus hub'?`The hub’s ${side>0?'right':'left'}-leg socket starts this chain; leave slack through the hip-yaw bearing.`:'Daisy-chained from the previous servo’s second socket; leave a service loop at the joint.'}`,{family:'motors',via});
      prev=b; prevName=`ID ${id}`;
    }
  }
  return routes;
}

export function createWiring(viewer, placement, motorData) {
  const T = window.__microquackThree;
  const group = new T.Group(); group.name = 'Microquack proposed wiring'; group.scale.setScalar(.001); viewer.scene.add(group);
  const routes = buildWiringRoutes(placement, motorData);
  function geometry(positions,indices) {
    const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(new Float32Array(positions),3));g.setIndex(indices);g.computeVertexNormals();return g;
  }
  function tube(points,radius) {
    let p=points.map(v=>new T.Vector3(...v));
    for(let pass=0;pass<2;pass++){const next=[p[0]];for(let i=0;i<p.length-1;i++){next.push(p[i].clone().lerp(p[i+1],.25),p[i].clone().lerp(p[i+1],.75));}next.push(p.at(-1));p=next;}
    const pos=[], idx=[], sides=8;
    for(let i=0;i<p.length;i++) {
      const tangent=p[Math.min(i+1,p.length-1)].clone().sub(p[Math.max(i-1,0)]).normalize();
      const up=new T.Vector3(Math.abs(tangent.y)>.9?1:0,Math.abs(tangent.y)>.9?0:1,0);
      const normal=tangent.clone().cross(up).normalize(), binormal=tangent.clone().cross(normal).normalize();
      for(let j=0;j<sides;j++){const a=j*Math.PI*2/sides;const v=p[i].clone().addScaledVector(normal,Math.cos(a)*radius).addScaledVector(binormal,Math.sin(a)*radius);pos.push(v.x,v.y,v.z);}
      if(i)for(let j=0;j<sides;j++){const a=(i-1)*sides+j,b=(i-1)*sides+(j+1)%sides,c=i*sides+j,d=i*sides+(j+1)%sides;idx.push(a,c,b,b,c,d);}
    }
    return geometry(pos,idx);
  }
  function box(center,size) {
    const pos=[];for(let i=0;i<8;i++)pos.push(...center.map((v,a)=>v+((i>>a)&1?1:-1)*size[a]/2));
    return geometry(pos,[0,2,1,1,2,3,4,5,6,5,7,6,0,1,4,1,5,4,2,6,3,3,6,7,0,4,2,2,4,6,1,3,5,3,7,5]);
  }
  const boards=[];
  for(const c of placement.components.filter(c=>c.kind!=='structure'&&!c.mesh_node)) {
    const material=new T.MeshStandardMaterial({color:c.color,roughness:.65,metalness:.05,transparent:true,opacity:.82});
    const mesh=new T.Mesh(box(c.center_mm,c.size_mm),material);mesh.userData.componentId=c.id;group.add(mesh);boards.push(mesh);
  }
  routes.forEach(r=>{r.mesh=new T.Mesh(tube(r.points,r.signal==='usb'||r.signal==='bus'?1.1:r.signal==='positive'?.7:.52),new T.MeshStandardMaterial({color:r.color,roughness:.45}));group.add(r.mesh);});
  let visible=false,filter='all',selected=-1,progress=routes.length,playing=false,speed=2,frame=0,last=0,componentFilter=null;
  const progressInput=$('[data-wire-progress]');progressInput.max=String(routes.length);
  $('[data-wire-count]').textContent=String(routes.length);
  $('[data-wire-list]').innerHTML=routes.map((r,i)=>`<button type="button" data-wire="${i}" aria-pressed="false"><i style="background:${r.color}"></i><span>${html(r.name)}</span></button>`).join('');
  function matches(r){return filter==='all'||(filter==='motors'?r.family==='motors':filter==='power'?['positive','ground'].includes(r.signal):!['positive','ground'].includes(r.signal));}
  function update(){
    group.visible=visible;
    $$('[data-wire-play], [data-wire-progress], [data-wire-speed], [data-wire-reset]').forEach(control=>control.disabled=!visible);
    boards.forEach(mesh=>{mesh.visible=$('[data-show-boards]').checked&&(!componentFilter||componentFilter.has(mesh.userData.componentId));mesh.material.opacity=selected>=0?.24:.82;mesh.material.depthWrite=selected<0;});
    const wiringOn=$('[data-show-wiring]').checked&&!componentFilter;
    routes.forEach((r,i)=>{r.mesh.visible=wiringOn&&matches(r)&&i<Math.ceil(progress);r.mesh.material.transparent=selected>=0;r.mesh.material.depthTest=selected!==i;r.mesh.renderOrder=selected===i?10:0;r.mesh.material.opacity=selected>=0&&selected!==i?.12:1;r.mesh.material.depthWrite=selected<0||selected===i;r.mesh.geometry.setDrawRange(0, i<Math.floor(progress)?Infinity:Math.floor((progress-i)*r.mesh.geometry.index.count/3)*3);});
    progressInput.value=String(Math.floor(progress));
    $('[data-wire-progress-label]').textContent=`${Math.floor(progress)} / ${routes.length}`;
    $('[data-wire-play]').textContent=playing?'Pause':'Play wiring';
    $('[data-wire-play]').setAttribute('aria-label',playing?'Pause wiring sequence':'Play wiring sequence');
    $$('[data-wire]').forEach((b,i)=>{b.hidden=!matches(routes[i]);b.setAttribute('aria-pressed',String(i===selected));});
  }
  function select(index){selected=index;const r=routes[index];$('[data-wire-detail]').innerHTML=`<h3>${html(r.name)}</h3><p>${html(r.detail)}</p><button type="button" data-clear-wire>Show all connections</button>`;$('[data-clear-wire]').addEventListener('click',clearSelection);update();}
  function clearSelection(){selected=-1;$('[data-wire-detail]').innerHTML='<h3>V5 wiring</h3><p>Built from the Open Duck Mini v2 parts. The Pi drives the bus adapter over UART in the head. All 14 servos run straight from the switched 2S pack through the hub in the torso, as on Open Duck. The UBEC on the torso deck sends 5 V up the neck to the Pi, and a thin 2S pair powers the adapter’s logic. Select a route for terminal instructions.</p>';update();}
  $$('[data-wire]').forEach(b=>b.addEventListener('click',()=>{pause();progress=routes.length;select(Number(b.dataset.wire));}));
  $$('[data-circuit]').forEach(b=>b.addEventListener('click',()=>{filter=b.dataset.circuit;$$('[data-circuit]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));clearSelection();}));
  function pause(){playing=false;cancelAnimationFrame(frame);update();}
  function tick(time){if(!playing)return;progress=Math.min(routes.length,progress+(time-last)/1000*speed*2);last=time;if(progress>=routes.length)playing=false;update();if(playing)frame=requestAnimationFrame(tick);}
  $('[data-wire-play]').addEventListener('click',()=>{if(playing){pause();return;}clearSelection();if(progress>=routes.length)progress=0;if(matchMedia('(prefers-reduced-motion: reduce)').matches){progress=Math.min(routes.length,Math.floor(progress)+1);update();return;}playing=true;last=performance.now();update();frame=requestAnimationFrame(tick);});
  progressInput.addEventListener('input',()=>{const value=Number(progressInput.value);pause();selected=-1;progress=value;clearSelection();});
  $('[data-wire-speed]').addEventListener('click',()=>{speed=speed===4?1:speed*2;$('[data-wire-speed]').textContent=`${speed}×`;});
  $('[data-wire-reset]').addEventListener('click',()=>{pause();progress=routes.length;clearSelection();});
  $('[data-show-wiring]').addEventListener('change',update);
  $('[data-show-boards]').addEventListener('change',update);
  update();
  return {setVisible(value){visible=value;if(!value)pause();update();},setComponentFilter(ids){componentFilter=ids?new Set(ids):null;if(componentFilter){pause();clearSelection();}update();},routes:routes.map(({mesh,...r})=>r)};
}
