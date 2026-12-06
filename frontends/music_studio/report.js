'use strict';
const originalDocument='<!doctype html>\n'+document.documentElement.outerHTML;
const data=JSON.parse(document.getElementById('reportData').textContent),$=id=>document.getElementById(id);
const film=$('film'),audio=$('audio'),rows=data.plan.segments,fps=data.settings.fps,duration=data.settings.duration;
let selected=-1,activePlayer=film,shotStop=null;
const responseNames={cut:'切换画面',action:'动作回应音乐',hold:'保持 / 承接'};
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n}
function seconds(x){return Number(x).toFixed(2)+'s'}
function clock(x){return String(Math.floor(x/60)).padStart(2,'0')+':'+String(Math.floor(x%60)).padStart(2,'0')}
film.src=data.media.video;film.poster=data.media.poster;audio.src=data.media.audio;
$('filmTitle').textContent=data.title;$('resolution').textContent='960 × 540 · 便携预览副本';$('revision').textContent=data.plan.revision.slice(0,12);$('footerVersion').textContent='制作计划 '+data.plan.revision.slice(0,12);$('intro').textContent=data.evidence.interpretation;
const anchorRows=rows.filter(r=>r.anchor);
for(const [value,label] of [[duration+'s','成片时长'],[rows.length,'个镜头'],[rows.length-1,'次切换'],[anchorRows.length,'个动作落点']]){const n=el('span');n.append(el('b','',value),document.createTextNode(label));$('stats').append(n)}
$('audioRange').textContent=`原片 ${seconds(data.settings.audio_start)}–${seconds(data.settings.audio_start+data.settings.audio_duration)} 的音乐选段；独立试听与视频播放互斥，避免双重声音。`;
$('scrub').max=duration;$('scrub').step=1/fps;
function showShot(index){if(index===selected)return;selected=index;const row=rows[index],obs=data.evidence.observations.find(o=>o.shot_id===row.shot_id);$('shotNumber').textContent=String(index+1).padStart(2,'0');$('response').textContent=responseNames[row.response];$('shotTitle').textContent=obs?.summary||row.shot_id;$('shotReason').textContent=row.reason;$('outputRange').textContent=`${seconds(row.start_frame/fps)}–${seconds(row.end_frame/fps)}`;$('sourceStart').textContent=seconds(row.source_start);$('speed').textContent=`${row.speed||1}×`;$('anchorDetail').textContent=row.anchor?`${row.anchor.label} → 成片 ${seconds(row.anchor.target_frame/fps)}。${row.anchor.basis}；观察误差约 ±${row.anchor.uncertainty_seconds??'未量化'}s。`:row.response==='hold'?'这一镜选择保留完整动作或留白，不为了节拍增加切换。':'这一镜用画面切换推进内容，切点不等同于动作峰值。';document.querySelectorAll('#shotTrack button').forEach((b,i)=>{b.classList.toggle('selected',i===index);b.setAttribute('aria-pressed',String(i===index))})}
function update(t){const time=Math.min(duration,Math.max(0,t));$('clock').textContent=`${clock(time)} / ${clock(duration)}`;$('scrub').value=time;$('playhead').style.left=time/duration*100+'%';let index=rows.findIndex(r=>time*fps>=r.start_frame&&time*fps<r.end_frame);showShot(index<0?rows.length-1:index);const sec=data.evidence.sections.find(s=>time>=s.start&&time<s.end)||data.evidence.sections.at(-1);$('sectionBasis').textContent=sec?`${sec.label}：${sec.basis}`:''}
function seek(t){shotStop=null;const safe=Math.max(0,Math.min(duration-1/fps,t));film.currentTime=safe;audio.currentTime=Math.min(safe,data.settings.audio_duration);update(safe)}
film.addEventListener('play',()=>{audio.pause();activePlayer=film});audio.addEventListener('play',()=>{film.pause();activePlayer=audio;shotStop=null});
film.addEventListener('timeupdate',()=>{if(activePlayer!==film)return;update(film.currentTime);if(shotStop!==null&&film.currentTime>=shotStop){film.pause();film.currentTime=Math.max(0,shotStop-1/fps);shotStop=null}});
audio.addEventListener('timeupdate',()=>{if(activePlayer!==audio)return;update(audio.currentTime)});
film.addEventListener('error',()=>{$('clock').textContent='视频加载失败，请重新打开完整 HTML'});audio.addEventListener('error',()=>{$('audioRange').textContent='音频加载失败，请重新打开完整 HTML'});
$('scrub').oninput=()=>seek(Number($('scrub').value));
$('playShot').onclick=async()=>{const row=rows[selected];audio.pause();film.currentTime=row.start_frame/fps;shotStop=row.end_frame/fps;activePlayer=film;try{await film.play()}catch{$('clock').textContent='请点击视频播放按钮'}};
for(const sec of data.evidence.sections){const b=el('button','',sec.label);b.style.flex=sec.end-sec.start;b.title=`${seconds(sec.start)}–${seconds(sec.end)}：${sec.basis}`;b.onclick=()=>seek(sec.start);$('emotionTrack').append(b)}
rows.forEach((row,i)=>{const b=el('button',row.response,String(i+1).padStart(2,'0'));b.style.flex=row.end_frame-row.start_frame;b.setAttribute('aria-label',`镜头 ${i+1}，${seconds(row.start_frame/fps)}，${responseNames[row.response]}`);b.title=row.reason;b.onclick=()=>seek(row.start_frame/fps);$('shotTrack').append(b);const tr=el('tr'),td=el('td');td.textContent=`${seconds(row.start_frame/fps)}–${seconds(row.end_frame/fps)}`;tr.append(td,el('td','',`${data.evidence.observations.find(o=>o.shot_id===row.shot_id)?.summary||row.shot_id} · ${responseNames[row.response]}`),el('td','',row.reason));const action=el('td'),go=el('button','','↗');go.setAttribute('aria-label',`查看镜头 ${i+1}`);go.onclick=()=>{seek(row.start_frame/fps);film.scrollIntoView({behavior:'smooth',block:'center'})};action.append(go);tr.append(action);$('shotTable').append(tr)});
for(let i=0;i<=6;i++)$('ruler').append(el('span','',seconds(duration*i/6)));
for(const row of anchorRows){const b=el('button','',`${seconds(row.anchor.target_frame/fps)} · ${row.anchor.label} ↗`);b.onclick=()=>seek(row.anchor.target_frame/fps);$('anchorButtons').append(b)}
const ns='http://www.w3.org/2000/svg';function shape(tag,attrs){const n=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);$('wave').append(n)}
const values=data.energy;const peak=Math.max(...values.map(v=>v.value),.001);values.forEach(v=>{const h=6+Math.sqrt(Math.max(0,v.value)/peak)*65;shape('rect',{x:v.time/duration*1000,y:(90-h)/2,width:Math.max(.5,(v.end-v.time)/duration*1000-1.5),height:h,fill:'#a6b69a',rx:1})});for(const row of rows.slice(1))shape('line',{x1:row.start_frame/fps/duration*1000,x2:row.start_frame/fps/duration*1000,y1:4,y2:86,stroke:'#52774e','stroke-width':1,'stroke-opacity':.55});for(const row of anchorRows)shape('circle',{cx:row.anchor.target_frame/fps/duration*1000,cy:45,r:4,fill:'#bf7841'});
document.querySelector('.caption').textContent=`${data.energy_label}曲线只提供时间参考，不代表情绪识别。末尾静音不拉伸填充；橙色落点来自关键动作观察，不要求每个鼓点都切镜。`;
const steps=[['理解输入','视频作为可剪素材；原片音轨提取为音乐参考。保留两者的源时间。'],['分析音画',`${data.shot_count} 个源镜头建立索引。音乐特征与转写提供线索，关键动作另看连续帧。`],['导演规划','先安排情绪推进，再为切换、动作或停留写明理由。不是见到鼓点就切。'],['工具执行',`${rows.length} 段素材按计划裁剪、合成。本版原速，没有新增抖动、字幕或模型生成画面。`],['检查产物',`${data.validation.frames} 帧实际解码检查。核对音轨和时间映射，动作识别误差另行记录。`]];for(const [i,[title,body]]of steps.entries()){const card=el('article','step');card.append(el('small','',String(i+1).padStart(2,'0')),el('h3','',title),el('p','',body));$('steps').append(card)}
$('actual').textContent=`本次采用已有素材剪辑，动作落点来自会话抽帧观察。没有独立远程视觉 API 调用，没有视频模型新生成画面，也没有使用变速或代码特效。末尾 ${data.settings.tail||0} 秒静音为收尾设计。`;
$('limitations').textContent=`证据边界：${data.evidence.provenance.limitations} ${data.validation.limits} 报告中的视频是同版剪辑的便携预览，技术检查数据来自正式导出。`;
$('shotCount').textContent=`${rows.length} 个镜头`;
$('saveReport').onclick=()=>{const blob=new Blob([originalDocument],{type:'text/html;charset=utf-8'});const url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download='VibeFilming-音乐制作说明.html';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
showShot(0);update(0);
