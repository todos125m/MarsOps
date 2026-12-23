"use strict";
const $ = id => document.getElementById(id);
const names = ["Reactor","Oxygen","Water recycling","Farm","ISRU","CO₂ scrubber"];
const keys = ["nuclear","ogs","recycler","farm","isru","scrubber"];
const fmt = n => n.toLocaleString("en-US",{maximumFractionDigits:2});
const time = h => "Day "+(1+Math.floor(h/24))+" · "+String(h%24).padStart(2,"0")+":00";
let run, active=0, timer=null, update=()=>{};
const timeline=$("timeline");
const buttons=names.map((name,i)=>{
  const b=document.createElement("button");
  b.onclick=()=>selectAsset(i);
  $("modules").append(b);
  return b;
});
try {
  update=outpost($("scene"));
} catch(error) {
  $("scene").style.backgroundImage="url(console/static.jpg)";
  $("view").hidden=true;
  $("help").textContent="WebGL unavailable · Static view";
}
function selectAsset(i){active=i; render();}
function render(){
  const h=Number(timeline.value);
  const frame=run.frames[h];
  const r=Object.fromEntries(missionData.fields.map((k,i)=>[k,frame[i]]));
  const states=keys.map(k=>k==="nuclear"?r.nuclear/20:k===run.asset?r.capacity:1);
  update(states);
  buttons.forEach((b,i)=>{
    b.className="module"+(states[i]<1?" bad":"");
    b.setAttribute("aria-pressed",String(i===active));
    b.innerHTML=names[i]+"<b>"+fmt(states[i]*100)+"%</b>";
  });
  $("clock").textContent=time(h)+" / "+run.days+" days";
  $("phase").textContent=r.nuclear<20?"Outage":r.shifted>0?"Shifted light":r.lead!==null?"Monitoring":"Nominal";
  const details=[
    "Generation · "+fmt(r.nuclear)+" kW",
    "Stored oxygen · "+fmt(r.oxygen)+" kg",
    "Stored water · "+fmt(r.water)+" kg",
    "Lighting load · "+fmt(r.crop)+" kW",
    "Local resource processing · "+fmt(r.local)+" kW",
    "CO₂ removal capacity · "+fmt(states[5]*100)+"%"
  ];
  $("detail").innerHTML="<b>"+names[active]+"</b>"+details[active];
  $("meters").innerHTML=[
    ["Battery",fmt(r.soc)+" kWh"],["Solar power",fmt(r.solar)+" kW"],
    ["Critical shortfall",fmt(r.shortage)+" kWh"],["Shifted lighting",fmt(r.shifted)+" kWh"],
    ["Water",fmt(r.water)+" kg"],["Food",fmt(r.food)+" kg"],
    ["Oxygen",fmt(r.oxygen)+" kg"],["Conditional lead",r.lead===null?"—":fmt(r.lead)+" h"]
  ].map(([k,v])=>"<article><small>"+k+"</small><b>"+v+"</b></article>").join("");
  document.querySelectorAll("#markers button").forEach(b=>b.setAttribute("aria-pressed",String(Number(b.dataset.hour)===h)));
}
function pause(){
  clearInterval(timer);timer=null;
  $("play").textContent="▶ Play";
}
function jump(h){
  timeline.value=Math.min(Number(timeline.max),Math.max(0,h));
  render();
  if(timeline.value===timeline.max) pause();
}
function loadRun(){
  pause();
  run=missionData.runs[$("scenario").selectedIndex*3+$("days").selectedIndex];
  $("key").textContent=run.key+" · "+run.frames.length.toLocaleString("en-US")+" hourly records";
  timeline.max=run.frames.length-1;
  active=0;
  $("markers").replaceChildren();
  for(const [label,h] of Object.entries(run.markers).sort((a,b)=>a[1]-b[1])){
    const b=document.createElement("button");
    b.textContent=label;b.dataset.hour=h;b.title=time(h);
    b.onclick=()=>{pause();jump(h);};
    $("markers").append(b);
  }
  $("context").textContent="Mission critical shortfall · M19 "+fmt(run.before)+" kWh → M20 "+fmt(run.after)+" kWh. Each frame shows the end of one simulated hour. Conditional lead is the expected time to a repeat fault if one occurs within four hours. A dash means no estimate is available.";
  jump(run.markers["First fault"]);
}
$("play").onclick=()=>{
  if(timer!==null){pause();return;}
  if(timeline.value===timeline.max)jump(0);
  $("play").textContent="Ⅱ Pause";
  timer=setInterval(()=>jump(Number(timeline.value)+Number($("speed").value)),250);
};
$("step").onclick=()=>{pause();jump(Number(timeline.value)+1);};
$("back").onclick=()=>{pause();jump(Number(timeline.value)-1);};
timeline.oninput=()=>{pause();render();};
$("scenario").onchange=$("days").onchange=loadRun;
$("results").innerHTML=missionData.groups.map(g=>"<tr>"+[g.name,fmt(g.n),g.old+" → "+g.new,fmt(g.saved)+" kWh",g.worse].map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("");
loadRun();
