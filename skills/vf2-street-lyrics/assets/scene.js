// A small perspective renderer shared by the canvas audition and VF2's frame renderer.
function musicStreetScene(canvas, cue, mode, intensity = 1) {
  const g = canvas.getContext('2d'), w = canvas.width, h = canvas.height;
  const smooth = t => (t = Math.max(0, Math.min(1, t)), t*t*(3-2*t));
  const words = cue.signs.length ? cue.signs : [{text:'◇', frame:cue.pivot}];
  const panels = words.map((word, i) => {
    const tex = document.createElement('canvas'); tex.width = 1024; tex.height = 240;
    const ctx = tex.getContext('2d');
    ctx.font = '900 172px "DIN Condensed", "Arial Narrow", "PingFang SC", sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    const color = i ? '#96f8ea' : '#ffd7a3';
    ctx.lineWidth=3;ctx.strokeStyle=color;ctx.strokeRect(18,16,988,208);
    for(let d=7;d>=0;d--){ctx.fillStyle=d?'#6e5271':color;ctx.fillText(word.text,512+d,128+d,940);}
    return tex;
  });
  // Pick a clear patch between strokes on the actual first sign. Its location
  // becomes the camera's world-space crossing point for narrow and wide glyphs.
  function opening(tex){
    const ctx=tex.getContext('2d'), pixels=ctx.getImageData(0,0,tex.width,tex.height).data;
    let best=-Infinity, point=[.5,.5];
    for(let y=78;y<=164;y+=6)for(let x=290;x<=734;x+=8){
      let clear=0;
      for(let r=2;r<=32;r+=3){
        const blocked=[[-r,0],[r,0],[0,-r],[0,r],[-r,-r],[r,r],[-r,r],[r,-r]]
          .some(([dx,dy])=>pixels[((y+dy)*tex.width+x+dx)*4+3]>28);
        if(blocked||pixels[(y*tex.width+x)*4+3]>28)break;
        clear=r;
      }
      const score=clear-.055*Math.abs(x-512)-.08*Math.abs(y-120);
      if(score>best){best=score;point=[x/tex.width,y/tex.height];}
    }
    return point;
  }
  const aperture=opening(panels[0]);
  let seed=163;const rand=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  const blocks=[];
  for(let z=7;z<163;z+=6.8)for(const side of [-1,1]){
    const x=side*(7+rand()*2), height=7+rand()*19, breadth=4+rand()*5;
    const lamps=Array.from({length:Math.ceil(height*1.5)},()=>Array.from({length:6},()=>rand()));
    blocks.push({x,z,side,height,breadth,lamps});
  }
  const sky=g.createLinearGradient(0,0,0,h);
  sky.addColorStop(0,'#101429');sky.addColorStop(.46,'#76546c');sky.addColorStop(.56,'#db9168');sky.addColorStop(1,'#131321');
  return frame=>{
    const length=Math.max(1,cue.end-cue.start), t=(frame-cue.start)/length;
    const peak=words[0].frame, approach=smooth((frame-cue.start)/Math.max(1,peak-cue.start));
    const tail=smooth((frame-peak)/Math.max(1,cue.end-peak));
    const hit=cue.beats.reduce((a,b)=>Math.max(a,frame>=b.frame?Math.exp(-(frame-b.frame)/(cue.fps*.075)):0),0);
    if(mode==='echo'){
      g.fillStyle='#191623';g.fillRect(0,0,w,h);
      const word=words.filter(v=>v.frame<=frame).at(-1)||words[0];
      const k=Math.exp(-Math.abs(frame-word.frame)/(cue.fps*.25));
      g.save();g.translate(w*.5,h*.48);g.rotate(-.065);
      g.font='900 '+Math.round(h*.29)+'px "DIN Condensed", "PingFang SC", sans-serif';
      g.textAlign='center';g.textBaseline='middle';
      for(let i=6;i>=0;i--){g.globalAlpha=i?.15+.055*(6-i):1;g.fillStyle=i?'#b267aa':'#ffeecc';
        g.fillText(word.text,-i*w*.013*k*intensity,i*h*.025*k*intensity,w*.86);}
      g.restore();return canvas;
    }
    const dive=mode==='dive', pass=mode==='pass';
    const travel=pass?5+approach*12+tail*26:4+18*t;
    const alignment=pass?smooth((travel-16)/10)*(1-smooth((travel-34)/10)):0;
    const crossX=-.6+(aperture[0]-.5)*11, crossY=7.2+(.5-aperture[1])*2.84;
    const baseX=dive?-2.3+3.5*approach:Math.sin(t*2)*1.45;
    const baseY=dive?4.8+15*(1-approach):4.4+1.5*t;
    const cameraX=baseX+(crossX-baseX)*alignment;
    const cameraY=baseY+(crossY-baseY)*alignment;
    const tilt=dive?-.48*(1-approach):-.025*Math.sin(t*3.1);
    const pitch=dive?-.47*(1-approach):.01;
    const focal=w*.82, cp=Math.cos(pitch),sp=Math.sin(pitch);
    function project(x,y,z){
      const d=z-travel,dy=y-cameraY,depth=d*cp+dy*sp;
      if(depth<.48)return null;
      return [(x-cameraX)*focal/depth,-(dy*cp-d*sp)*focal/depth];
    }
    function polygon(vertices,fill){
      const p=vertices.map(a=>project(...a));if(p.some(a=>!a))return;
      g.fillStyle=fill;g.beginPath();g.moveTo(...p[0]);for(const v of p.slice(1))g.lineTo(...v);g.closePath();g.fill();
    }
    function building(b){
      const {x,z,side,height:top,breadth,lamps}=b,far=z+5.7,outer=x+side*breadth;
      polygon([[x,0,z],[outer,0,z],[outer,top,z],[x,top,z]],'#272737');
      polygon([[x,0,z],[x,0,far],[x,top,far],[x,top,z]],side>0?'#181d2b':'#303141');
      for(let j=0;j<lamps.length;j++)for(let i=0;i<6;i++)if(lamps[j][i]>.36){
        const a=x+side*(.25+i*breadth/6.3),y=.4+j*.64;
        polygon([[a,y,z-.02],[a+side*.24,y,z-.02],[a+side*.24,y+.16,z-.02],[a,y+.16,z-.02]],
          lamps[j][i]>.9?'#bf997b':lamps[j][i]>.72?'#69838c':'#444a58');}
      polygon([[x,.4,z],[x,top,z],[x+.035,top,z],[x+.035,.4,z]],side>0?'#548e99':'#aa748c');
    }
    function billboard(i,z){
      const elapsed=frame-words[i].frame;
      const growth=.08+.92*smooth(1+elapsed/(cue.fps*.22));const y=i?3.9:7.2;
      const half=5.5,rise=1.42*growth;
      const tx=panels[i],cx=i?.9:-.6,angle=i?.15:-.16;
      // Slice the world plane so even the glyphs and their counters share perspective.
      for(let j=0;j<24;j++){
        const lx=-half+j*half/12,rx=lx+half/12;
        const a=project(cx+lx,y+rise,z+lx*angle),b=project(cx+rx,y+rise,z+rx*angle),c=project(cx+lx,y-rise,z+lx*angle);
        if(!a||!b||!c)continue;
        g.save();g.transform((b[0]-a[0])/(tx.width/24),(b[1]-a[1])/(tx.width/24),
            (c[0]-a[0])/tx.height,(c[1]-a[1])/tx.height,...a);
        g.drawImage(tx, j*tx.width/24,0,tx.width/24,tx.height,0,0,tx.width/24+.4,tx.height);g.restore();
      }
    }
    g.fillStyle=sky;g.fillRect(0,0,w,h);g.save();g.translate(w/2,h*.49);g.rotate(tilt);
    polygon([[-90,0,travel+1],[90,0,travel+1],[90,0,180],[-90,0,180]],'#161a27');
    for(let z=160;z>travel+2;z-=5)for(const x of [-4,4])polygon([[x,0,z],[x+.07,0,z],[x+.07,0,z+2],[x,0,z+2]],'#6c7176');
    const draw=blocks.filter(o=>o.z+6>travel).map(b=>({z:b.z,fn:()=>building(b)}));
    words.forEach((word,i)=>{const z=pass?32+i*22:33+i*4;draw.push({z,fn:()=>billboard(i,z)});});
    draw.sort((a,b)=>b.z-a.z);for(const item of draw)item.fn();
    g.restore();
    if(mode==='glass'){g.fillStyle='#0a141528';for(let l=0;l<h;l+=3)g.fillRect(0,l,w,1);
      g.strokeStyle='#364447';g.lineWidth=Math.max(6,h*.034);g.strokeRect(0,0,w,h);}
    const glow=g.createRadialGradient(w*.5,h*.46,h*.22,w*.5,h*.46,w*.66);
    glow.addColorStop(0,'#08082000');glow.addColorStop(1,'#06061ac0');g.fillStyle=glow;g.fillRect(0,0,w,h);
    if(hit>.02){g.fillStyle='rgba(144,209,215,'+(hit*.04*intensity)+')';g.fillRect(0,0,w,h);}
    return canvas;
  };
}
