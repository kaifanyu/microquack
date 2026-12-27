// Shared by the workbench and the standalone, script-free wiring diagram.
// Coordinates are page units. Actual assembly coordinates live in wiring.js.
const ink = '#202420', muted = '#58655f', outline = '#bfc9c2';
const red = '#b83d2b', orange = '#b55c0a', ground = '#374958', blue = '#226ea4';
const green = '#15715b', purple = '#7751ad', pink = '#a23970';
const width = 1180;
const escape = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
const group = (attrs, contents) => `<g ${attrs}>${contents}</g>\n`;
const translate = (x,y,contents) => group(`transform="translate(${x} ${y})"`, contents);
const text = (x,y,s,size=16,color=ink,weight=500,align='middle') =>
  `<text x="${x}" y="${y}" fill="${color}" font-size="${size}" font-weight="${weight}" text-anchor="${align}">${escape(s)}</text>`;
const box = (x,y,w,h,r=10,fill='white',stroke=outline) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="1.6"/>`;
const dot = (x,y,r,color) => `<circle cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`;

// Small symbols distinguish components even where the same voltage passes through.
const symbols = {
  battery: 'M-16 -9 H14 V9 H-16 Z M17 -3 V3 M-11 -5 V5 M-5 -5 V5 M1 -5 V5 M7 -5 V5',
  bms: 'M0 -13 L12 -9 V-2 Q12 8 0 14 Q-12 8 -12 -2 V-9 Z M-5 0 L-1 4 L6 -4',
  wago: 'M-16 -10 H16 V10 H-16 Z M-10 -5 V4 M0 -5 V4 M10 -5 V4',
  switch: 'M-9 -9 H9 A9 9 0 0 1 9 9 H-9 A9 9 0 0 1 -9 -9 Z M4 0 A5 5 0 1 0 14 0 A5 5 0 1 0 4 0',
  ubec: 'M-17 -8 H-6 L3 6 H16 M10 0 L16 6 L10 12 M-17 1 H-10 M-13 -3 V5 M-17 11 H-9',
  splice: 'M15 -1 H-14 M1 -1 V11 M-14 -3 V1 M15 -3 V1 M-1 11 H3 M-2 -1 A3 3 0 1 0 4 -1 A3 3 0 1 0 -2 -1',
  pi: 'M-16 -10 H16 V10 H-16 Z M-12 -6 H12 M-4 -1 H3 V6 H-4 Z M-12 5 H-9 M9 5 H12',
  servo: 'M-12 -6 H12 V11 H-12 Z M-15 -2 H-12 M12 -2 H15 M-4 -6 V-11 M-13 -11 H6 M-6 4 H3',
  adapter: 'M-15 -11 H15 V11 H-15 Z M-10 -6 H-2 V6 H-10 Z M4 -6 H10 M4 0 H10 M4 6 H10',
  motors: 'M-16 -8 H-8 V9 H-16 Z M-4 -8 H4 V9 H-4 Z M8 -8 H16 V9 H8 Z M-12 -12 V-8 M0 -12 V-8 M12 -12 V-8',
  amp: 'M-14 -5 H-7 L2 -12 V12 L-7 5 H-14 Z M7 -5 Q11 0 7 5 M11 -10 Q18 0 11 10',
  charger: 'M-9 -8 H9 A8 8 0 0 1 9 8 H-9 A8 8 0 0 1 -9 -8 Z M-8 0 H8',
};

function device(x,y,icon,title,subtitle,color,link='') {
  const content = box(-88,-55,176,110,12)
    + `<path d="${symbols[icon]}" transform="translate(0 -27)" stroke="${color}" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`
    + text(0,10,title,20,ink,650) + text(0,35,subtitle,15,muted);
  return translate(x,y,link ? group(`data-sheet-link="${link}"`, content) : content);
}

export const example = {pi:1, jaw:0.5, amp:0.2, bus:2, eff:90};
export function estimate(packV, {pi, jaw, amp, bus, eff}) {
  // The HENGE listing gives 7 V minimum input. Below it the regulated output is unknown.
  const regulated = packV >= 7;
  const output = regulated ? pi + jaw + amp : NaN;
  const input = eff > 0 && eff <= 100 ? 5 * output / (packV * eff / 100) : NaN;
  return {packV, regulated, pi:regulated ? pi : NaN, jaw:regulated ? jaw : NaN, amp:regulated ? amp : NaN,
    bus, output, input, pack:input + bus};
}

function reading(load, branch, rail='pack') {
  const volts = {pack:load.packV, half:load.packV / 2, gnd:0,
    five:load.regulated ? 5 : NaN, logic:load.regulated ? 3.3 : NaN}[rail];
  const amps = load[branch];
  return `${Number.isFinite(volts) ? volts.toFixed(1) : '—'} V · ${Number.isFinite(amps) ? (amps >= 1000 ? amps.toExponential(1) : amps.toFixed(2)) : '—'} A`;
}

function connection(route, content, description) {
  const label = [route.id, route.name, description].filter(Boolean).join(' · ');
  return group(`data-power-wire="${route.index}" aria-label="${escape(label)}"`,content);
}

// Only right-angle bends. Arrowheads follow the final segment and stop at the pad.
function wire(points,color,{dashed=false,arrow=true,both=false,weight=3}={}) {
  const d = 'M' + points.map(p=>p.join(' ')).join(' L');
  function tip([x,y],[a,b]) {
    const angle = Math.atan2(y-b,x-a)*180/Math.PI;
    return `<path d="M0 0 L-13 -6 L-13 6 Z" fill="${color}" transform="translate(${x} ${y}) rotate(${angle})"/>`;
  }
  return `<path d="${d}" fill="none" stroke="transparent" stroke-width="24"/>`
    + `<path class="trace" d="${d}" fill="none" stroke="${color}" stroke-width="${weight}" stroke-linejoin="round"${dashed?' stroke-dasharray="7 6"':''}/>`
    + (both ? tip(points[0],points[1]) : dot(...points[0],4,color))
    + (arrow ? tip(points.at(-1),points.at(-2)) : dot(...points.at(-1),4,color));
}

// Portrait layout uses two columns. Each entry is [polyline, label x, label y].
// The same net IDs, readings and terminal names drive both layouts.
const portrait = {
  W01: [[[198,80],[342,80]],270,80],
  W04: [[[430,135],[430,215]],334,175],
  W06: [[[342,270],[198,270]],270,270],
  W07: [[[110,325],[110,405]],202,365],
  W09: [[[198,460],[342,460]],270,460],
  W08: [[[110,515],[110,595]],193,555],
  W14: [[[430,515],[430,595]],347,555],
  W15: [[[430,705],[430,785]],354,745],
  W18: [[[342,650],[265,650],[265,840],[198,840]],179,745],
  A04: [[[342,675],[285,675],[285,1030],[198,1030]],215,935],
  A05: [[[198,1030],[285,1030],[285,675],[342,675]],215,935],
  W02: [[[198,47],[342,47]],270,47],
  W03: [[[342,113],[198,113]],270,113],
  W10: [[[430,215],[430,135]],334,175],
  W12: [[[198,270],[342,270]],270,270],
  W11: [[[198,460],[270,460],[270,340],[380,340],[380,325]],185,365],
  W05: [[[110,595],[110,515]],202,555],
  W13: [[[460,405],[460,325]],374,374],
  W16: [[[430,595],[430,515]],347,555],
  W17: [[[430,785],[430,705]],354,745],
  W19: [[[198,840],[265,840],[265,650],[342,650]],179,745],
};

function distribution(routes,load,returns,narrow) {
  const ids = new Map(routes.map(r=>[r.id,r]));
  const parts = [];
  function lead(id,points,x,y,branch,terminals,rail='pack',passive=false) {
    if (narrow) [points,x,y] = portrait[id];
    const color = {pack:red, five:orange, half:blue, gnd:ground}[rail];
    const value = reading(load,branch,rail);
    const caption = text(x,y-12,value,value.length>15?14:17,color,650) + text(x,y+24,id+' · '+terminals,14,muted);
    parts.push(connection(ids.get(id),wire(points,color,{dashed:passive,arrow:!passive})+caption,value));
  }
  const mobileParts = {
    battery:[110,80], bms:[430,80], 'WAGO 1':returns?[110,650]:[430,270],
    switch:[110,270], 'WAGO 2':[110,460], 'WAGO 3':[430,270],
    charger:[110,460], adapter:returns?[110,270]:[110,650],
    ubec:[430,460], splice:[430,650], pi:[430,840], servo:[110,840], amp:[110,1030],
  };
  function part(x,y,icon,title,subtitle,color,link) {
    if (narrow) {
      if (icon==='motors') return;
      [x,y] = mobileParts[icon==='wago'?title:icon];
      if (icon==='adapter' && !returns) {
        subtitle='14 × STS3215';
        link='bus';
      }
    }
    parts.push(device(x,y,icon,title,subtitle,color,link));
  }
  part(110,91,'battery','Battery','2 × 18650 · 2S',red);
  part(430,91,'bms','BMS','2S protection',green);
  if (!returns) {
    part(750,91,'wago','WAGO 1','J1 · always live',red,'returns');
    part(1070,91,'switch','Switch','S1 · ON',green);
    part(1070,296,'wago','WAGO 2','J2 · switched',red);
    part(750,296,'ubec','UBEC',load.regulated?'IN+ to 5 V OUT':'Below 7 V input',orange);
    part(430,296,'splice','Head splice','T+ · 5 V',orange);
    part(110,296,'pi','Pi Zero 2 W','Pin 2 · 5 V',green,'pinout');
    part(110,501,'servo','Jaw servo','SG92R · red',orange,'pinout');
    part(430,501,'amp','Amplifier','MAX98357A · VIN',purple,'pinout');
    part(1070,501,'adapter','Bus adapter','Waveshare (A)',pink,'pinout');
    part(750,501,'motors','14 × STS3215','Two servo chains',pink,'bus');
    lead('W01',[[198,91],[342,91]],270,91,'pack','+ to B+');
    lead('W04',[[518,91],[662,91]],590,91,'pack','P+ to J1.2');
    lead('W06',[[838,91],[982,91]],910,91,'pack','J1.3 to COM');
    lead('W07',[[1070,146],[1070,241]],970,194,'pack','outer to J2.3');
    lead('W09',[[982,296],[838,296]],910,296,'input','J2.2 to IN+');
    lead('W14',[[662,296],[518,296]],590,296,'output','OUT to T+','five');
    lead('W15',[[342,296],[198,296]],270,296,'pi','T+ to pin 2','five');
    lead('A04',[[430,351],[430,446]],510,399,'amp','T+ to VIN','five');
    lead('W18',[[370,351],[370,399],[110,399],[110,446]],240,399,'jaw','T+ to jaw +','five');
    lead('W08',[[1070,351],[1070,446]],970,399,'bus','J2.1 to DC+');
    if (!narrow) parts.push(group('data-sheet-link="bus"',wire([[982,501],[838,501]],pink)
      + text(910,489,reading(load,null),17,pink,650) + text(910,525,'Ports 1 + 2',14,muted)));
  } else {
    part(750,91,'wago','WAGO 3','J3 · common −',ground);
    part(1070,91,'adapter','Bus adapter','DC− terminal',pink,'pinout');
    part(110,296,'wago','WAGO 1','J1 · always live',red,'power');
    part(430,296,'charger','2S charger','USB-C unplugged',blue);
    part(750,296,'ubec','UBEC','IN− and OUT−',orange);
    part(750,501,'splice','Head splice','T− · GND',ground);
    part(430,501,'pi','Pi Zero 2 W','Pin 6 · GND',green,'pinout');
    part(1070,501,'servo','Jaw servo','SG92R · brown',orange,'pinout');
    part(1070,296,'amp','Amplifier','MAX98357A · GND',purple,'pinout');
    lead('W02',[[198,58],[342,58]],270,58,null,'tap to BM','half',true);
    lead('W03',[[342,124],[198,124]],270,124,'pack','B− to −','gnd');
    lead('W10',[[662,91],[518,91]],590,91,'pack','J3.2 to P−','gnd');
    lead('W12',[[982,91],[838,91]],910,91,'bus','DC− to J3.3','gnd');
    lead('W05',[[198,296],[342,296]],270,296,null,'J1.1 to BAT','pack',true);
    lead('W11',[[518,296],[617,296],[617,197],[702,197],[702,146]],530,197,null,'GND to J3.1','gnd',true);
    lead('W13',[[750,241],[750,146]],850,194,'input','IN− to J3.4','gnd');
    lead('A05',[[1070,351],[1070,399],[810,399],[810,446]],950,399,'amp','GND to T−','gnd');
    lead('W16',[[750,446],[750,351]],650,399,'output','T− to OUT−','gnd');
    lead('W17',[[518,501],[662,501]],590,501,'pi','pin 6 to T−','gnd');
    lead('W19',[[982,501],[838,501]],910,501,'jaw','jaw − to T−','gnd');
    if (!narrow) parts.push(text(42,469,'Dashed lines',18,ink,650,'start')
      +text(42,497,'Cell sensing and idle charger.',16,muted,500,'start')
      +text(42,525,'J3 slot 5 stays free.',16,muted,500,'start'));
  }
  return parts.join('');
}

// GPIO header viewed from the component side, HDMI on the left. Numbers
// inside the contacts are physical positions. GPIO labels are BCM numbers.
const header = [
  '3V3','5V',2,'5V',3,'GND',4,14,'GND',15,17,18,27,'GND',22,23,'3V3',24,10,'GND',
  9,25,11,8,'GND',7,0,1,5,'GND',6,12,13,'GND',19,16,26,20,'GND',21,
];

function pinout(routes,load,narrow) {
  const byPin = new Map(routes.filter(r=>r.pin).map(r=>[r.pin,r]));
  const connections = {
    1: ['BNO055 IMU','VIN',reading(load,null,'logic'),green],
    2: ['Head splice +','5V · W15',reading(load,'pi','five'),orange,'in'],
    3: ['BNO055 IMU','SDA','GPIO2 · I²C data',blue,'both'],
    5: ['BNO055 IMU','SCL','GPIO3 · I²C clock',blue],
    6: ['Head splice −','GND · W17',reading(load,'pi','gnd'),ground],
    8: ['Bus adapter','TX','GPIO14 · TXD',green],
    9: ['BNO055 IMU','GND',reading(load,null,'gnd'),ground,'in'],
    10:['Bus adapter','RX','GPIO15 · RXD',purple,'in'],
    12:['Amplifier','BCLK','GPIO18 · I²S clock',purple],
    14:['Bus adapter','GND','GND · UART reference',ground,'ref'],
    33:['Jaw servo','PWM','GPIO13 · PWM',green],
    35:['Amplifier','LRC','GPIO19 · I²S frame',purple],
    40:['Amplifier','DIN','GPIO21 · I²S data',purple],
  };
  const mid = narrow ? 270 : 590;
  const out = [box(mid-62,10,124,672,16,'#e1eee7','#a2bdae')];
  header.forEach((func,i)=>{
    const pin = i+1, odd = pin%2, side = odd ? -1 : 1;
    const x = mid+side*27, y = 32+Math.floor(i/2)*33;
    const pad = (color,fg) => (pin===1 ? box(x-14,y-14,28,28,3,color,color) : dot(x,y,14,color))
      + text(x,y+5.3,pin,16,fg,700);
    if (!connections[pin]) {
      out.push(pad('#f9fbf9',muted),text(x+side*58,y+5,Number.isInteger(func)?'GPIO'+func:func,15,muted,500,odd?'end':'start'));
      return;
    }
    const route = byPin.get(pin);
    const [device,padName,signal,color,dir] = connections[pin];
    if (narrow) {
      const path = [[x+side*14,y],[x+side*68,y]];
      const title = device.replace('BNO055 IMU','IMU').replace('Bus adapter','Bus').replace('Amplifier','Amp').replace('Head splice +','').replace('Head splice −','');
      const align = odd ? 'end' : 'start', labelX = x+side*76;
      out.push(connection(route, wire(dir==='in'?path.reverse():path,color,{both:dir==='both',arrow:dir!=='ref',weight:2.6})
        + text(labelX,y-1,title+' '+padName,15,color,650,align)
        + text(labelX,y+12,signal,13,muted,500,align) + pad(color,'white'),signal));
      return;
    }
    const end = odd ? 290 : 890;
    const path = [[x+side*14,y],[end,y]];
    const terminalX = odd ? 24 : 890;
    const line = wire(dir==='in'?path.reverse():path,color,{both:dir==='both',arrow:dir!=='ref',weight:2.6});
    // Interrupt the line for a readable signal legend; the other end names the exact pad.
    const labelX = odd ? 416 : 764;
    const w = Math.max(140,signal.length*8.6+18);
    out.push(connection(route, line
      + box(labelX-w/2,y-13,w,26,4,'#fff','none') + text(labelX,y+5.5,signal,16,color,650)
      + box(terminalX,y-14,266,28,6,'white',outline)
      + text(terminalX+12,y+5.5,device,16,ink,550,'start')+text(terminalX+252,y+5.5,padName,16,color,700,'end')
      + pad(color,'white'),signal));
  });
  // Camera and speaker use separate connectors. Neither uses header pins.
  const camera = routes.find(r=>r.ends.includes('camera'));
  const amp = narrow ? [20,190,350,170,786] : [807,970,1052,106,451];
  const [ax,a1,a2,aw,ay] = amp;
  const speaker = [
    box(ax,ay,a1-ax,46)+text((ax+a1)/2,ay+29,'MAX98357A',17,ink,600),
    box(a2,ay,aw,46)+text(a2+aw/2,ay+29,'Speaker',17,ink,600),
    ...['A06','A07'].map((id,i)=>connection(routes.find(r=>r.id===id),
      wire([[a1,ay+12+i*22],[a2,ay+12+i*22]],purple,{arrow:false,weight:2.6})+text((a1+a2)/2,i?ay+52:ay+6,i?'−':'+',15,purple,600),'Isolated pair')),
  ].join('');
  if (narrow) {
    out.push(text(15,285,'Pi Zero 2 W',20,ink,650,'start'),
      text(15,311,'Top · HDMI left',16,muted,500,'start'),
      text(15,336,'Pin 1 · square',15,muted,500,'start'),
      text(15,361,'GPIO = BCM',16,muted,500,'start'),
      text(525,335,'UART · A',17,ink,650,'end'),
      text(525,361,'≤ 3.3 V',16,muted,500,'end'),
      connection(camera,box(20,708,170,46)+text(105,737,'Camera',17,ink,600)
        +wire([[190,731],[350,731]],blue,{arrow:false})+text(270,720,'22-pin flex',15,blue,600)
        +box(350,708,170,46)+text(435,737,'Pi CSI',17,ink,600),'22-pin CSI'),
      speaker);
    return out.join('');
  }
  out.push(
    text(30,269,'Raspberry Pi Zero 2 W',23,ink,650,'start'),
    text(30,301,'Component side · HDMI on the left',17,muted,500,'start'),
    text(30,329,'Square pad = pin 1. GPIO labels use BCM.',16,muted,500,'start'),
    text(30,357,'Numbers inside circles are physical pins.',16,muted,500,'start'),
    connection(camera,box(28,404,128,44)+text(92,432,'Camera',17,ink,600)
      +wire([[156,426],[302,426]],blue,{arrow:false})+text(229,413,'22-pin flex',15,blue,600)
      +box(302,404,108,44)+text(356,432,'Pi CSI',17,ink,600),'22-pin CSI'),
    text(810,338,'Motor bus · UART',20,ink,650,'start'),
    text(810,366,'Jumpers A · TX to TX, RX to RX.',16,muted,500,'start'),
    text(810,393,'Verify ≤ 3.3 V before connecting.',16,muted,500,'start'),
    speaker,
    text(807,526,'Its 5 V and GND come from the head splice.',16,muted,500,'start'),
  );
  return out.join('');
}

function bus(routes,load,narrow) {
  if (narrow) {
    const out = [];
    for (const port of [1,2]) {
      const x = port===1 ? 95 : 365;
      out.push(text(x+32,35,'Port '+port,21,pink,650),
        text(x+32,60,port===1?'Head + right leg':'Left leg',16,muted));
      routes.filter(route=>route.port===port).forEach((route,i)=>{
        const y = 127+i*94;
        out.push(connection(route,wire([[x,y-55],[x,y-20]],pink)
          +text(x+16,y-32,reading(load,null),15,pink,600,'start')
          +box(x-78,y-20,219,38)+text(x+31,y+5,'ID '+route.ends[1].split(':')[1]+' · '+route.joint.replaceAll('_',' '),16,ink,600),reading(load,null)));
      });
    }
    return out.join('');
  }
  // Keep the order resolved from motor_routes.json in buildWiringRoutes.
  const out = [device(110,91,'adapter','Port 1','Head + right leg',pink,'pinout'),
    device(110,501,'adapter','Port 2','Left leg',pink,'pinout')];
  const port1 = routes.filter(r=>r.port===1), port2 = routes.filter(r=>r.port===2);
  const positions = [
    ...Array.from({length:4},(_,i)=>[350+240*i,91]),
    ...Array.from({length:5},(_,i)=>[1070-240*i,296]),
  ];
  function chain(list,stops,start) {
    let [px,py] = start;
    list.forEach((route,i)=>{
      const [x,y] = stops[i], dx = Math.sign(x-px);
      const from = [px+dx*(i?56:88),py+(dx?0:44)];
      const to = [x-dx*56,y-(dx?0:44)];
      const cx = (from[0]+to[0])/2-(dx?0:78), cy = (py+y)/2;
      const id = route.ends[1].split(':')[1];
      out.push(connection(route, wire([from,to],pink)
        + text(cx,cy-10,load.packV.toFixed(1)+' V',17,pink,650)
        + text(cx,cy+22,'— A',16,muted)
        + box(x-56,y-44,112,88)+text(x,y-3,'ID '+id,20,ink,650)
        + text(x,y+21,route.joint.replace(/^(left|right)_/,'').replaceAll('_',' '),15,muted), reading(load,null)));
      [px,py] = [x,y];
    });
  }
  chain(port1,positions,[110,91]);
  chain(port2,port2.map((_,i)=>[310+198*i,501]),[110,501]);
  return out.join('');
}

export const sheets = {
  power: {title:'Power flow',height:592,draw:(routes,load,narrow)=>distribution(routes,load,false,narrow),
    hint:'Switch on · USB-C unplugged. The BMS passes pack voltage. The UBEC steps it down for the Pi, jaw and amplifier.'},
  returns: {title:'Returns',height:592,draw:(routes,load,narrow)=>distribution(routes,load,true,narrow),
    hint:'Arrows follow the return current. Voltages use local ground. Charge only with the switch off.'},
  pinout: {title:'Pi pinout',height:692,draw:pinout,
    hint:'Pi Zero 2 W · top view. The amplifier takes its power from the head splice. Camera uses CSI.'},
  bus: {title:'Servo bus',height:592,draw:bus,
    hint:'One adapter, two ports. Each arrow is a V+ / GND / DATA cable. Proposed split, individual loads unknown.'},
};

export function diagramSize(name,narrow) {
  return narrow ? [540,name==='pinout'?862:name==='bus'?920:1110] : [width,sheets[name].height];
}

export function diagram(name,routes,load,narrow=false) {
  const sheet = sheets[name];
  const content = sheet.draw(routes.map((route,index)=>({...route,index})),load,narrow);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${diagramSize(name,narrow).join(' ')}" role="group" aria-label="${sheet.title}" font-family="Inter, Segoe UI, sans-serif">\n${content}</svg>`;
}
