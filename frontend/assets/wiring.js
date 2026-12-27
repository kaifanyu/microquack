/* Wiring explorer. Geometry shares the viewer's bundled Three.js instance.
 * World coordinates are mm. E5 layout: the Open Duck Mini v2 wiring in the V5 body.
 * Power wires come from harness.json, whose paths are checked against the model in the rest pose.
 * Its amplifier and speaker wires (A) are drawn paths and its camera ribbon is an estimate. Other signal leads are schematic. The Pi end uses the GPIO grid of the E5 stand-in.
 */
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const COLORS = {positive: '#bf352a', ground: '#303a42', data: '#157367', usb: '#7751ad', sda:'#197eb5', scl:'#b57a13', sense:'#3f6fc4', five:'#d9772b', bus:'#b0407a'};
const html = (s) => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// harness.json id -> what the wire joins. ends are placement.json ids.
const HARNESS = {
  W01:['Holder + → BMS B+',['battery','bms'],'Red wire, 8.4 V when full, to the BMS’s B+ (8.4 V) pad.'],
  W02:['Holder middle → BMS BM',['battery','bms'],'Blue wire from between the two cells, 4.2 V when full, to the BMS’s middle pad. The BMS uses it to balance the cells.'],
  W03:['Holder − → BMS B−',['battery','bms'],'Black wire, 0 V, to the BMS’s B− pad.'],
  W04:['BMS P+ → WAGO 1',['bms','wago_1'],'Protected battery positive into WAGO 1.'],
  W05:['Charger BAT → WAGO 1',['charger','wago_1'],'The charger’s 8.4 V output. It charges through the BMS, so WAGO 1 stays live when the switch is off. Use the 2S board; the 4S one charges to 16.8 V.'],
  W06:['WAGO 1 → switch centre',['wago_1','switch'],'To the slide switch’s centre pin.'],
  W07:['Switch outer → WAGO 2',['switch','wago_2'],'From one outer pin. The other outer pin stays free. All servo, Pi and jaw current passes here, so check the switch’s rating.'],
  W08:['WAGO 2 → servo adapter +',['wago_2','servo_adapter'],'Switched 2S (6.0–8.4 V) across the deck and up the neck to the adapter’s screw terminal. It carries the current of all 14 servos. Wire the terminal before closing the head: the roof sits 1.4 mm above it.'],
  W09:['WAGO 2 → UBEC IN+',['wago_2','ubec'],'Switched 2S into the UBEC on the torso deck.'],
  W10:['BMS P− → WAGO 3',['bms','wago_3'],'P− is the one ground for the whole duck.'],
  W11:['Charger GND → WAGO 3',['charger','wago_3'],'The charger’s ground.'],
  W12:['WAGO 3 → servo adapter −',['wago_3','servo_adapter'],'Ground to the adapter’s screw terminal, sized like the positive wire.'],
  W13:['WAGO 3 → UBEC IN−',['wago_3','ubec'],'Ground to the UBEC input.'],
  W14:['UBEC 5 V → splice in the head',['ubec','pi_zero2w','jaw_servo'],'Set the UBEC to 5 V and measure it first. In the head this wire splits to the Pi and the jaw servo.'],
  W16:['UBEC GND → splice in the head',['ubec','pi_zero2w','jaw_servo'],'Ground beside the 5 V wire, split in the same place.'],
  W15:['5 V splice → Pi pin 2',['ubec','pi_zero2w'],'Soldered to physical pin 2 (5 V). Pins 2 and 4 are the Pi’s 5 V rail itself, with nothing in front of them. There is no room for Dupont housings under the roof.'],
  W17:['GND splice → Pi pin 6',['ubec','pi_zero2w'],'Soldered to GPIO pin 6.'],
  W18:['5 V splice → jaw servo +',['ubec','jaw_servo'],'Red wire. Never switched 2S: that reaches 8.4 V and the SG92R is a 4.8–6 V servo. A blocked jaw draws about 0.75 A; if the Pi resets when the jaw moves, look here first.'],
  W19:['GND splice → jaw servo −',['ubec','jaw_servo'],'Brown wire. Also the reference for the signal wire.'],
  A01:['Pi pin 12 → amp BCLK',['pi_zero2w','audio_amp'],'I2S bit clock from GPIO18.'],
  A02:['Pi pin 35 → amp LRC',['pi_zero2w','audio_amp'],'I2S frame clock from GPIO19.'],
  A03:['Pi pin 40 → amp DIN',['pi_zero2w','audio_amp'],'I2S sound data from GPIO21.'],
  A04:['5 V splice → amp VIN',['ubec','audio_amp'],'Joins the UBEC’s 5 V in the head, where the jaw servo does. Never the battery or the servo bus.'],
  A05:['GND splice → amp GND',['ubec','audio_amp'],'Joins the UBEC’s ground in the head.'],
  A06:['Amp + → speaker',['audio_amp','speaker'],'Goes only between the amplifier and the speaker, never to ground.'],
  A07:['Amp − → speaker',['audio_amp','speaker'],'Goes only between the amplifier and the speaker, never to ground.'],
};
// Wires are listed and switched on or off by these groups.
export const GROUPS = {
  battery:'Battery and charging', motorpower:'Switched battery power', five:'5 V supply', neck_head:'Servo cables, neck',
  right_leg:'Servo cables, right leg', left_leg:'Servo cables, left leg', signals:'Signal wires', speaker:'Speaker wires',
};
const PATHS = {
  model:'Path checked against the model at rest. Not built yet.',
  estimated:'Estimated path between estimated sockets. Not built yet.',
  drawn:'Drawn path, not measured.',
  ribbon:'Estimated folded path, fitted in the model. Not measured or tried with a real ribbon.',
};
// W15 ends on physical pin 2. Odd pins are one pitch toward the USB edge.
export function piContact(pin2, pin) {
  return [pin2[0] - (pin % 2) * 2.54, pin2[1], pin2[2] + Math.floor((pin - 1) / 2) * 2.54];
}

export function buildWiringRoutes(placement, motorData, harness) {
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
    // The hardware at each end, as a placement id or "motor:<ID>". Pass options.ends when an end is a bare point.
    const ends = options.ends || [from, to];
    if (ends.some(end => typeof end !== 'string')) throw new Error(`Route "${name}" needs options.ends`);
    routes.push({name,signal,detail,points,ends,pin:options.pin,color:COLORS[signal],group:'signals',path:'drawn'});
  }
  // Schematic waypoints (assembly mm) for the neck, behind the neck servos.
  const NECK = [[4, 172, -8], [17, 182, -8], [18, 240, -8], [13, 298, -8], [12, 306, -23], [21, 313, -22]];
  const neckDown = (...above) => [...NECK.slice().reverse(), ...above];

  // ---- power, in the order it is wired
  const wires = new Map(harness.wires.map(wire=>[wire.id,wire]));
  for (const [id,[name,ends,detail]] of Object.entries(HARNESS)) {
    const wire = wires.get(id);
    if (!wire) throw new Error(`harness.json has no wire "${id}"`);
    ends.forEach(point);
    const n = Number(id.slice(1)), audio = id[0]==='A';
    const group = audio ? 'speaker' : [8,9,12,13].includes(n) ? 'motorpower' : n>13 ? 'five' : 'battery';
    routes.push({id,name,pin:({W15:2,W17:6,A01:12,A02:35,A03:40})[id],signal:wire.signal,detail:`${detail} First cut length: ${wire.cut_mm} mm.`,points:wire.points,radius:wire.radius,ends,color:wire.color,group,path:audio?'drawn':'model'});
  }

  // Follow the 2.54 mm rows along +Z. Keep each lead separate above the Pi.
  const pin2 = wires.get('W15').points.at(-1);
  function piLead(pin, target, signal, name, detail, options) {
    const start = piContact(pin2, pin);
    const z = start[2];
    // Pins 1 and 5 are beside the E5 5 V pair. Fan their leads away
    // from that pair rather than running both wires down the same line.
    const lane = pin===1 ? z-2.6 : pin===5 ? z+2.6 : z;
    const high = pin % 2 ? 322.6 : 321;
    const via = [[start[0], high, lane], [53, high, lane], ...options.via];
    add(name, start, target, signal, detail, {...options, pin, via, ends:['pi_zero2w', options.end || target]});
  }
  // ---- signals
  piLead(8, [6.4,319.6,14.75], 'data', 'Pi pin 8 TXD → adapter TX','UART from GPIO14 to the adapter’s TX/RX/GND header, jumper caps on A (UART). Waveshare’s wiring page says connect TX–TX and RX–RX; verify the logic levels before connecting. Enable the UART (raspi-config: no serial login shell, serial port on) and add dtoverlay=miniuart-bt, so the full UART runs GPIO14/15 at the servos’ 1 Mbit/s and Bluetooth stays on, on the slower mini UART, for your Xbox controller. Point the Open Duck runtime at /dev/serial0 instead of /dev/ttyACM0. Solder the header wires: the roof is about 2 mm above the header.',
    {end:'servo_adapter',via:[[46,319,8],[6.4,321,8]]});
  piLead(10, [8.94,319.6,14.75], 'data', 'Pi pin 10 RXD ← adapter RX','UART into GPIO15 from the adapter header’s RX pin (same-name wiring per Waveshare). Waveshare doesn’t state the header’s logic level: power the adapter on its own and measure its TX and RX pins to GND; both must read 3.3 V or less before you connect them to the Pi.',
    {end:'servo_adapter',via:[[46,319,11],[8.94,321,11]]});
  piLead(14, [11.48,319.6,14.75], 'ground', 'Pi pin 14 GND → adapter GND','UART ground to the header’s GND pin.',
    {end:'servo_adapter',via:[[46,319,14],[11.48,321,14]]});
  // ---- jaw servo: not on the bus. Its 5 V and ground are W18 and W19; the Pi sends the pulses.
  const jaw = motorData.pwm_servos.find(servo=>servo.component==='jaw_servo');
  const jawLead = dx => [jaw.lead_exit_world_mm[0],jaw.lead_exit_world_mm[1]+dx,jaw.lead_exit_world_mm[2]];
  const JAW_DOWN = [[13,308,-20],[12,298,-23],[15,288,-24]];
  piLead(33, jawLead(-1.2), 'data', 'Pi pin 33 → jaw servo signal','Orange wire to GPIO13 (physical pin 33): 50 Hz servo pulses, 1–2 ms. Open Duck used this pin for its left antenna, which this build leaves out. The SG92R is an ordinary hobby servo, so it doesn’t go on the bus. Find the jaw’s end stops with small steps before you drive it: its travel hasn’t been measured.',{end:'jaw_servo',via:[[47,318,18],[35,316,17],[30,315,-20],[21,314,-20],...JAW_DOWN]});
  const imuChip = components.get('imu')?.short_label || 'IMU';
  const imuAddr = imuChip === 'BNO085' ? '0x4A' : '0x28';
  for (const [label,pin,signal,lane,pad] of [['3.3 V',1,'positive',0,0],['SDA',3,'sda',1,3],['SCL',5,'scl',2,4],['GND',9,'ground',3,2]]) {
    // The IMU stand-in has VIN, 3Vo, GND, SDA, SCL, RST along its top edge.
    const dz = lane * 2.54;
    const toImu = neckDown([-26,154,0]).map(([x,y,z])=>[x,y,z+dz]);
    piLead(pin, [-33.4,148.9,-6.35+pad*2.54], signal, `Pi pin ${pin} → ${imuChip} ${label}`,`Pi physical pin ${pin} → ${imuChip} ${label==='3.3 V'?'VIN':label}, as on Open Duck, through the neck (about 35 cm, 26 AWG; twist SDA and SCL each with a ground). Address ${imuAddr}. Keep the I2C settings that work on your Open Duck, and check for read errors before using it for balance. The IMU sits on the rigid casing front, inside the torso, with its pin row at the top: solder the wires to the pads, because there is no room in front for Dupont plugs.`,{end:'imu',via:toImu});
  }
  // The camera ribbon: two flat runs joined by a 45° fold, from hardware/experimental/E5/source/ribbon_route.json. The part list starts at the Pi, so the path does too.
  const {from_camera, to_pi, length_mm} = harness.ribbon;
  routes.push({name:'Pi CSI → camera',signal:'usb',group:'signals',path:'ribbon',color:'#ee8420',ends:['pi_zero2w','camera'],
    points:[...from_camera,...to_pi.slice(1)].reverse(),ribbon:harness.ribbon,
    detail:`${length_mm} mm camera ribbon, 22 pins at the Pi and 15 at the camera, folded above the Pi. Use a camera cable, not a display (DSI) cable. The contacts face the circuit board at both ends. Lay it in before the amplifier wires A01, A02 and A03, which run above it.`});

  // ---- servo bus: two chains, one from each adapter port. Every segment is a standard 3-wire servo cable.
  const motors = motorData.motors;
  // Port labels are local to each case. The path begins and ends at plug tails.
  function plug(socket, tail) {
    const {center_mm: p, width_axis: u, height_axis: v} = socket;
    return {
      center: p.map((x,i)=>(x+tail[i])/2),
      size: p.map((x,i)=>Math.abs(x-tail[i])+8.9*Math.abs(u[i])+3.9*Math.abs(v[i])),
    };
  }
  const used = new Set();
  for (const port of [1,2]) {
    let from = 'servo_adapter';
    let previous;
    while (true) {
      const motor = motors.find(m=>m.data_from===from && m.incoming.port===port);
      if (!motor) break;
      const {motor_id:id, joint, incoming, loom} = motor;
      const {source_socket:start, target_socket:end, points_mm:points} = incoming;
      const to = `motor:${id}`;
      for (const key of [`${from}/${start}`, `${to}/${end}`]) {
        if (used.has(key)) throw new Error(`Socket already used: ${key}`);
        used.add(key);
      }
      const source = previous ? previous.sockets[start] : motorData.adapter_ports[start];
      const label = previous ? `ID ${previous.motor_id} · ${start}` : `Adapter ${start}`;
      const risk = id===10 || id===20;
      const color = risk ? '#af398f' : id>=30 ? COLORS.bus : ['','#7355ab','#008bce','#008b65','#ef6216'][id%10];
      routes.push({
        name:`${label} → ID ${id} · ${end}`, ends:[from,to], joint, port, points,
        signal:'bus', group:loom, path:'estimated', color, radius:1.5,
        plugs:[plug(source,points[0]),plug(motor.sockets[end],points.at(-1))],
        detail:`Port ${port} · ${joint.replaceAll('_',' ')}. V+, GND and DATA. A/B mark estimated socket positions. `+
          (risk ? 'Possible pinch during sitting and rising. Check cable travel before fitting.' :
           id>=30 ? 'Rest pose only. Check the neck loop through its full travel.' :
           'Leave slack at moving joints. Check the fit with the actual plugs.'),
      });
      previous = motor;
      from = to;
    }
  }
  if (used.size !== motors.length*2) throw new Error('Incomplete servo chain');
  return routes;
}

export function createWiring(viewer, placement, connections, onSelection) {
  const T = window.__microquackThree;
  const group = new T.Group(); group.name = 'Microquack proposed wiring'; group.scale.setScalar(.001); viewer.scene.add(group);
  const routes = connections.map(route => ({...route}));
  function geometry(positions,indices) {
    const g=new T.BufferGeometry();g.setAttribute('position',new T.BufferAttribute(new Float32Array(positions),3));g.setIndex(indices);g.computeVertexNormals();return g;
  }
  function tube(points,radius,smooth) {
    let p=points.map(v=>new T.Vector3(...v)).filter((v,i,all)=>!i || !v.equals(all[i-1]));
    for(let pass=0;smooth && pass<2;pass++){const next=[p[0]];for(let i=0;i<p.length-1;i++){next.push(p[i].clone().lerp(p[i+1],.25),p[i].clone().lerp(p[i+1],.75));}next.push(p.at(-1));p=next;}
    const pos=[], idx=[], sides=8;
    let normal;
    for(let i=0;i<p.length;i++) {
      const tangent=p[Math.min(i+1,p.length-1)].clone().sub(p[Math.max(i-1,0)]).normalize();
      const up=new T.Vector3(Math.abs(tangent.y)>.9?1:0,Math.abs(tangent.y)>.9?0:1,0);
      // Transport the cross-section around bends without flipping at vertical tangents.
      if (normal) normal.addScaledVector(tangent,-normal.dot(tangent));
      if (!normal || normal.lengthSq()<1e-8) normal=tangent.clone().cross(up);
      normal.normalize();
      const binormal=tangent.clone().cross(normal).normalize();
      for(let j=0;j<sides;j++){const a=j*Math.PI*2/sides;const v=p[i].clone().addScaledVector(normal,Math.cos(a)*radius).addScaledVector(binormal,Math.sin(a)*radius);pos.push(v.x,v.y,v.z);}
      if(i)for(let j=0;j<sides;j++){const a=(i-1)*sides+j,b=(i-1)*sides+(j+1)%sides,c=i*sides+j,d=i*sides+(j+1)%sides;idx.push(a,b,c,b,d,c);}
    }
    return geometry(pos,idx);
  }
  // Flat ribbon, 16 mm wide and 11.5 mm over the last 12 mm at the Pi. Drawn from the Pi, like its route.
  function strip({from_camera,to_pi}) {
    const [fx,fy,fz]=to_pi[0], half=8, rows=[];
    from_camera.forEach(([x,y,z])=>rows.push([-half,half].map(w=>x<fx+w?[fx+w,fy,fz+w]:[x,y,z+w]))); // edges end on the 45° crease
    let left=0;
    const toEnd=to_pi.map((p,i)=>to_pi.slice(i+1).reduce((sum,q,k)=>sum+Math.hypot(...q.map((v,a)=>v-to_pi[i+k][a])),0));
    to_pi.forEach(([x,y,z],i)=>{
      if(z<fz-half)left=1;
      const w=toEnd[i]>12?half:5.75;
      rows.push([-w,w].map(d=>!left&&z>fz+d?[x+d,fy,fz+d]:[x+d,y,z]));
    });
    rows.reverse();
    const idx=[];
    for(let i=1;i<rows.length;i++){const a=2*i-2;idx.push(a,a+1,a+2,a+1,a+3,a+2);}
    return geometry(rows.flat(2),idx);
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
  routes.forEach(r=>{
    const radius = r.radius ?? (r.signal==='usb' ? 1.1 : r.signal==='positive' ? .7 : .52);
    r.mesh=new T.Mesh(r.ribbon?strip(r.ribbon):tube(r.points,radius,r.signal!=='bus'),new T.MeshStandardMaterial({color:r.color,roughness:.45,side:r.ribbon?T.DoubleSide:T.FrontSide}));
    group.add(r.mesh);
    r.connectors = (r.plugs || []).map(({center,size})=>{
      const connector = new T.Mesh(box(center,size),new T.MeshStandardMaterial({color:0xfff8dd,roughness:.6}));
      r.mesh.add(connector);
      return connector;
    });
  });
  const hidden=new Set(); // wire groups switched off
  let visible=false,selected=-1,progress=routes.length,playing=false,speed=2,frame=0,last=0,componentFilter=null,hardware=null;
  const progressInput=$('[data-wire-progress]');progressInput.max=String(routes.length);
  $('[data-wire-count]').textContent=String(routes.length);
  $('[data-wire-list]').innerHTML=Object.entries(GROUPS).map(([key,label])=>{
    const list=routes.map((r,i)=>[r,i]).filter(([r])=>r.group===key);
    return `<details><summary><input type="checkbox" data-wire-group="${key}" aria-label="Show ${html(label)}" checked>${html(label)} <span>${list.length}</span></summary>`+
      list.map(([r,i])=>`<button type="button" data-wire="${i}" aria-pressed="false"><i style="background:${r.color}"></i><span>${html(r.name)}</span></button>`).join('')+'</details>';
  }).join('');
  const matches=r=>!hidden.has(r.group);
  function toggleGroup(key,on){hidden[on?'delete':'add'](key);$(`[data-wire-group="${key}"]`).checked=on;}
  function update(){
    group.visible=visible;
    $$('[data-wire-play], [data-wire-progress], [data-wire-speed], [data-wire-reset]').forEach(control=>control.disabled=!visible);
    // One selected route, or every wire on the selected hardware, stays solid; the rest fades.
    const lit=selected>=0?new Set([selected]):hardware?new Set(routes.flatMap((r,i)=>r.ends.includes(hardware)?[i]:[])):null;
    boards.forEach(mesh=>{mesh.visible=$('[data-show-boards]').checked&&(!componentFilter||componentFilter.has(mesh.userData.componentId));const faded=lit&&mesh.userData.componentId!==hardware;mesh.material.opacity=faded?.24:.82;mesh.material.depthWrite=!faded;});
    const wiringOn=$('[data-show-wiring]').checked;
    routes.forEach((r,i)=>{
      const mesh = r.mesh;
      const shown = componentFilter ? r.ends.includes('pi_zero2w') : matches(r);
      mesh.visible=wiringOn && shown && (!componentFilter || selected<0 || selected===i) && i<Math.ceil(progress);
      const on=!lit || lit.has(i);
      if (mesh.material.transparent !== !!lit) {
        mesh.material.transparent=!!lit;
        mesh.material.needsUpdate=true;
      }
      mesh.material.depthTest=!lit || !on;
      mesh.renderOrder=lit && on ? 10 : 0;
      mesh.material.opacity=on ? 1 : .12;
      mesh.material.depthWrite=on;
      const fraction = Math.max(0,progress-i);
      r.connectors.forEach((connector,end)=>{
        connector.visible = fraction > 0 && fraction >= end;
        connector.material.transparent = !on;
        connector.material.opacity = mesh.material.opacity;
        connector.material.depthTest = mesh.material.depthTest;
        connector.material.depthWrite = on;
        connector.renderOrder = mesh.renderOrder;
      });
      mesh.geometry.setDrawRange(0, fraction>=1 ? Infinity : Math.floor(fraction*mesh.geometry.index.count/3)*3);
    });
    progressInput.value=String(Math.floor(progress));
    $('[data-wire-progress-label]').textContent=`${Math.floor(progress)} / ${routes.length}`;
    $('[data-wire-play]').textContent=playing?'Pause':'Play wiring';
    $('[data-wire-play]').setAttribute('aria-label',playing?'Pause wiring sequence':'Play wiring sequence');
    $$('[data-wire]').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.wire)===selected)));
  }
  function select(index){selected=index;onSelection(index);const r=routes[index];$('[data-wire-detail]').innerHTML=`<h3>${html(r.name)}</h3><p>${html(r.detail)}</p><p>${PATHS[r.path]}</p><button type="button" data-clear-wire>Show all connections</button>`;$('[data-clear-wire]').addEventListener('click',clearSelection);update();}
  function clearSelection(){
    selected=-1;
    onSelection(-1);
    $('[data-wire-detail]').innerHTML='<h3>E5 wiring</h3><p>Select a wire or a connected Pi pin for its terminals and installation notes.</p>';
    update();
  }
  function showRoute(index){
    pause();
    toggleGroup(routes[index].group,true);
    progress=routes.length;
    select(index);
  }
  function setHardware(id){if(id===hardware)return;hardware=id;if(id){pause();progress=routes.length;}clearSelection();}
  $$('[data-wire]').forEach(b=>b.addEventListener('click',()=>showRoute(Number(b.dataset.wire))));
  $$('[data-wire-group]').forEach(box=>box.addEventListener('change',()=>{toggleGroup(box.dataset.wireGroup,box.checked);clearSelection();}));
  $$('[data-all-wires]').forEach(b=>b.addEventListener('click',()=>{for(const key of Object.keys(GROUPS))toggleGroup(key,b.dataset.allWires==='on');clearSelection();}));
  function pause(){playing=false;cancelAnimationFrame(frame);update();}
  function tick(time){if(!playing)return;progress=Math.min(routes.length,progress+(time-last)/1000*speed*2);last=time;if(progress>=routes.length)playing=false;update();if(playing)frame=requestAnimationFrame(tick);}
  $('[data-wire-play]').addEventListener('click',()=>{if(playing){pause();return;}clearSelection();if(progress>=routes.length)progress=0;if(matchMedia('(prefers-reduced-motion: reduce)').matches){progress=Math.min(routes.length,Math.floor(progress)+1);update();return;}playing=true;last=performance.now();update();frame=requestAnimationFrame(tick);});
  progressInput.addEventListener('input',()=>{const value=Number(progressInput.value);pause();selected=-1;progress=value;clearSelection();});
  $('[data-wire-speed]').addEventListener('click',()=>{speed=speed===4?1:speed*2;$('[data-wire-speed]').textContent=`${speed}×`;});
  $('[data-wire-reset]').addEventListener('click',()=>{pause();progress=routes.length;clearSelection();});
  $('[data-show-wiring]').addEventListener('change',update);
  $('[data-show-boards]').addEventListener('change',update);
  update();
  return {setVisible(value){visible=value;if(!value)pause();update();},setComponentFilter(ids){componentFilter=ids?new Set(ids):null;if(componentFilter){pause();progress=routes.length;if(!routes[selected]?.pin)clearSelection();}update();},pause,showRoute,clearSelection,setHardware,boards,routes:connections};
}
