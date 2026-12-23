function outpost(el) {
 const T=THREE, scene=new T.Scene(), camera=new T.PerspectiveCamera(36,1,.1,160)
 const renderer=new T.WebGLRenderer({antialias:true,preserveDrawingBuffer:true})
 renderer.setPixelRatio(Math.min(1.6,devicePixelRatio))
 const canvas=renderer.domElement
 el.prepend(canvas)
 scene.background=new T.Color(0xf1ad76)
 scene.fog=new T.FogExp2(0xe19768,.019)
 scene.add(new T.HemisphereLight(0xfff9f0,0x956255,1.8))
 const sun=new T.DirectionalLight(0xffebc3,3.3)
 sun.position.set(-16,14,-7)
 scene.add(sun)
 renderer.shadowMap.enabled=true
 renderer.shadowMap.type=T.PCFSoftShadowMap
 sun.castShadow=true
 Object.assign(sun.shadow.camera,{left:-15,right:15,top:15,bottom:-15,near:.5,far:60})
 sun.shadow.mapSize.set(1024,1024)
 sun.shadow.bias=-.0006
 let seed=19
 const rand=()=> (seed=seed*16807%2147483647)/2147483647
 const mats=new Map()
 function mesh(g,c,x,y,z,parent=scene){
   if(!mats.has(c))mats.set(c,new T.MeshStandardMaterial({color:c,roughness:.82,flatShading:true}))
   let m=new T.Mesh(g,mats.get(c))
   m.position.set(x,y,z);parent.add(m);m.castShadow=m.receiveShadow=true;return m
 }
 const cube=new T.BoxGeometry(),cylinder=new T.CylinderGeometry(1,1,1,24),stone=new T.DodecahedronGeometry()
 function box(x,y,z,w,h,d,c,p){let m=mesh(cube,c,x,y,z,p);m.scale.set(w,h,d);return m}
 function cyl(x,y,z,r,h,c,p){let m=mesh(cylinder,c,x,y,z,p);m.scale.set(r,h,r);return m}
 const white=0xe6e1d4,gray=0x46525b,dark=0x1d303e,red=0xc84a1a
 const ground=new T.PlaneGeometry(160,160,150,150)
 ground.rotateX(-Math.PI/2)
 const v=ground.attributes.position
 for(let i=0;i<v.count;i++){
   let x=v.getX(i),z=v.getZ(i),r=Math.hypot(x,z)
   v.setY(i,Math.max(0,Math.min(1,(r-10)/22))*(3+2*Math.cos(x*.33)+1.8*Math.sin(z*.56)+rand()*2)+rand()*.05-.05)
 }
 ground.computeVertexNormals()
 mesh(ground,0xb86541,0,0,0).castShadow=false
 for(let i=0;i<330;i++){
   let x=rand()*44-22,z=rand()*44-22,s=.04+rand()**3*.62
   if(Math.hypot(x,z)<8)s*=.12
   let rock=mesh(stone,i%2?0x874432:0x9d5436,x,0,z)
   rock.scale.set(s,s*.7,s*.82);rock.rotation.y=x
 }
 const loc=[[-5,-2],[0,-4],[4.5,-2],[-4,2.4],[5,2.7],[0,2.9]]
 const lamps=[]
 for(let [i,[x,z]] of loc.entries()){
   let g=new T.Group();scene.add(g);g.position.set(x,0,z)
   const tube=cyl(x/2,.72,z/2,.42,Math.hypot(x,z),white)
   tube.quaternion.setFromUnitVectors(new T.Vector3(0,1,0),new T.Vector3(x,0,z).normalize())
   box(0,.14,0,2.85,.26,2.55,gray,g)
   if(i===3){
     mesh(new T.SphereGeometry(1.48,16,8,0,Math.PI*2,0,Math.PI/2),0x6daaa2,0,.49,0,g)
     for(let j=0;j<6;j++)mesh(new T.TorusGeometry(1.49,.044,5,24,Math.PI),white,0,.49,0,g).rotation.y=j*Math.PI/6
     cyl(0,.36,0,1.54,.33,white,g)
   }else if(i===0||i===4){
     for(let k of [-.7,.7]){
       let h=i?1.64:2.45
       cyl(k,h/2+.24,0,.62,h,white,g)
       for(let y of [.5,h-.1,h+.24])cyl(k,y,0,.65,.16,y===.5?gray:red,g)
       cyl(k,h+.35,0,.44,.2,gray,g)
     }
   }else{
     cyl(0,1.04,0,.94,2.64,white,g).rotation.z=Math.PI/2
     for(let k of [-1.33,-.94,.94,1.33])cyl(k,1.04,0,.97,.11,gray,g).rotation.z=Math.PI/2
     for(let k of [-1.4,1.4])cyl(k,1.04,0,.68,.14,red,g).rotation.z=Math.PI/2
     box(0,1.24,.92,1.65,.32,.08,dark,g)
     for(let k=-2;k<=2;k++)box(.32*k,1.24,.977,.23,.18,.04,0xf5bd6d,g)
     box(0,2,0,1.1,.19,.61,gray,g)
   }
   cyl(1.2,1,.98,.045,2,gray,g)
   let lamp=cyl(1.2,2,.98,.11,.26,white,g)
   lamp.material=new T.MeshBasicMaterial();lamps.push(lamp)
 }
 cyl(0,1.23,0,1.61,2.35,white)
 for(let y of [.37,1.7,2.25])cyl(0,y,0,1.66,.25,y===1.7?dark:red)
 cyl(0,2.53,0,1.25,.25,gray);cyl(0,3.24,0,.06,1.4,white)
 mesh(new T.SphereGeometry(.74,22,10,0,Math.PI*2,2.1,1.04),white,0,4.32,0).rotation.z=.72
 for(let j=0;j<2;j++)for(let k=0;k<6;k++){
   let x=-6.5+k*2.35,z=5.45+j*1.6
   cyl(x,.47,z,.057,.95,gray)
   let p=box(x,.92,z,2.24,.09,1.37,dark);p.rotation.x=.39
   for(let a=-2;a<=2;a++)box(a*.196,.55,0,.006,.12,.98,0x98b1c2,p)
   box(0,.56,0,1,.12,.018,white,p)
 }
 let yaw=.43,pitch=.57,zoom=21,down
 const labels=loc.map(([x,z],i)=>{
    let b=document.createElement('button');b.textContent=names[i];b.className='pin'
    b.onclick=()=>selectAsset(i);el.append(b)
    return {b,v:new T.Vector3(x,i===0?3.4:2.5,z)}
 })
 function draw(){
   let w=el.clientWidth,h=el.clientHeight
   camera.aspect=w/h;camera.updateProjectionMatrix()
   let d=zoom*Math.max(1,1.35/camera.aspect)
   camera.position.set(d*Math.sin(yaw)*Math.cos(pitch),d*Math.sin(pitch)+.55,d*Math.cos(yaw)*Math.cos(pitch))
   camera.lookAt(0,.55,0);renderer.render(scene,camera)
   for(let {v,b} of labels){
     let a=v.clone().project(camera)
     b.style.left=(1+a.x)*50+'%';b.style.top=(1-a.y)*50+'%'
   }
 }
 new ResizeObserver(()=>{renderer.setSize(el.clientWidth,el.clientHeight);draw()}).observe(el)
 canvas.onpointerdown=e=>{down=e;canvas.setPointerCapture(e.pointerId)}
 canvas.onpointermove=e=>{if(down){yaw-=(e.clientX-down.clientX)*.009;pitch=Math.max(.18,Math.min(1.44,pitch+(e.clientY-down.clientY)*.008));down=e;draw()}}
 canvas.onlostpointercapture=()=>down=null
 function scale(n){zoom=Math.max(12,Math.min(36,zoom+n));draw()}
 canvas.onwheel=e=>{e.preventDefault();scale(Math.sign(e.deltaY))}
 $('plus').onclick=()=>scale(-2);$('minus').onclick=()=>scale(2)
 $('home').onclick=()=>{yaw=.43;pitch=.57;zoom=21;draw()}
 let prev=''
 return states=>{
   if(prev===states.join())return
   prev=states.join()
   labels.forEach(({b},i)=>{b.classList.toggle('bad',states[i]<1);lamps[i].material.color.set(states[i]<1?0xff2500:0x59ffcd)})
   draw()
 }
}
