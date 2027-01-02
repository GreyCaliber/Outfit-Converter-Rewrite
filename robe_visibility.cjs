// Fixed orthographic camera and the same binary texture cutout as the viewer.
// Render garment and body separately so rear-facing layers do not count twice.
const fs = require('node:fs')
const job = JSON.parse(fs.readFileSync(0, 'utf8'))
const unpack = (s,T=Float32Array)=>new T(Uint8Array.from(Buffer.from(s,'base64')).buffer)
const W=job.size, scale=W/(job.span||136)
const body=unpack(job.body,Uint16Array), robe=job.robe&&unpack(job.robe,Uint16Array)
const uv=job.uv&&unpack(job.uv), alpha=job.mask&&unpack(job.mask.bits,Uint8Array)
const {w:tw,h:th}=job.mask||{}
function raster(vertices,faces,angle,pitch,cull=faces===body){
  const c=Math.cos(angle),s=Math.sin(angle),cp=Math.cos(pitch),sp=Math.sin(pitch)
  const p=new Float32Array(vertices.length),depth=new Float32Array(W*W).fill(-Infinity)
  for(let i=0;i<p.length;i+=3){
    const x=vertices[i],y=vertices[i+1],z=vertices[i+2]-80,d=x*s+y*c
    p[i]=W/2+scale*(x*c-y*s)
    p[i+1]=W/2-scale*(z*cp-d*sp)
    p[i+2]=d*cp+z*sp
  }
  for(let i=0;i<faces.length;i+=3){
    const a=faces[i]*3,b=faces[i+1]*3,k=faces[i+2]*3
    const x=p[a],y=p[a+1],z=p[a+2]
    const ex=p[b]-x,ey=p[b+1]-y,fx=p[k]-x,fy=p[k+1]-y,d=ex*fy-ey*fx
    if(Math.abs(d)<1e-7 || (cull && d<0))continue
    const left=Math.max(0,Math.ceil(Math.min(x,p[b],p[k])))
    const right=Math.min(W-1,Math.floor(Math.max(x,p[b],p[k])))
    const top=Math.max(0,Math.ceil(Math.min(y,p[b+1],p[k+1])))
    const bottom=Math.min(W-1,Math.floor(Math.max(y,p[b+1],p[k+1])))
    for(let r=top;r<=bottom;r++)for(let col=left;col<=right;col++){
      const u=((col-x)*fy-(r-y)*fx)/d,v=((r-y)*ex-(col-x)*ey)/d
      if(u<0||v<0||u+v>1)continue
      const h=(1-u-v)*z+u*p[b+2]+v*p[k+2],idx=r*W+col
      if(h<=depth[idx])continue
      if(faces===robe){
        const A=faces[i]*2,B=faces[i+1]*2,C=faces[i+2]*2
        const tx=Math.floor(tw*((1-u-v)*uv[A]+u*uv[B]+v*uv[C]))
        const ty=Math.floor(th*((1-u-v)*uv[A+1]+u*uv[B+1]+v*uv[C+1]))
        const bit=((ty%th+th)%th)*tw+((tx%tw+tw)%tw)
        if(!(alpha[bit>>3]&(1<<(bit&7))))continue
      }
      depth[idx]=h
    }
  }
  return depth
}
const results={}
const pieces=(job.pieces||[]).map(m=>({...m,faces:unpack(m.faces,Uint16Array)}))
function armor(skin,parts,a,b){
  const top=new Float32Array(W*W).fill(-Infinity),owner=new Uint16Array(W*W)
  const scores={}
  const c=Math.cos(a),s=Math.sin(a),cp=Math.cos(b),sp=Math.sin(b)
  for(const [i,p] of pieces.entries()){
    const z=raster(parts[p.name],p.faces,a,b,!p.double)
    scores[p.name]={visible:0,near:0,deep:0,area:0}
    if(job.belly)Object.assign(scores[p.name],{covered:0,blocked:0})
    for(let j=0;j<z.length;j++)if(z[j]>top[j]){top[j]=z[j];owner[j]=i}
  }
  for(let j=0;j<top.length;j++)if(Number.isFinite(top[j])){
    const score=scores[pieces[owner[j]].name],gap=skin[j]-top[j]
    score.area++
    if(gap<0)score.visible++
    else if(gap<=2)score.near++
    else score.deep++
    if(job.belly && Number.isFinite(skin[j])){
      // Invert the orthographic projection at the skin hit. Ignore remote
      // back panels visible through an intentional opening.
      const x=(j%W-W/2)/scale,z=(W/2-Math.floor(j/W))/scale
      const y=(skin[j]*cp-z*sp)*c-x*s,h=80+z*cp+skin[j]*sp
      if(y>job.belly.minY && h<88 && gap<job.belly.depth){
        score.covered++
        if(gap>=0)score.blocked++
      }
    }
  }
  return scores
}
for(const [pose,frame] of Object.entries(job.frames)){
  const bodyV=unpack(frame.body)
  const outfits=Object.entries(frame.garments).map(([key,s])=>[key,pieces.length?
    Object.fromEntries(Object.entries(s).map(([name,v])=>[name,unpack(v)])):unpack(s)])
  const views=results[pose]={}
  for(const [view,[yaw,tilt]] of Object.entries(job.views)){
    const a=yaw*Math.PI/180,b=tilt*Math.PI/180
    const skin=raster(bodyV,body,a,b), scores=views[view]={}
    for(const [key,coords] of outfits){
      if(pieces.length){
        const target=coords.body?raster(coords.body,body,a,b):skin
        scores[key]=armor(target,coords,a,b)
        continue
      }
      const shell=raster(coords,robe,a,b)
      let visible=0,area=0,near=0,deep=0
      for(let j=0;j<shell.length;j++)if(Number.isFinite(shell[j])){
        area++
        const gap=skin[j]-shell[j]
        if(gap<0)visible++
        else if(gap<=2)near++
        else deep++
      }
      scores[key]={visible,area,near,deep,percent:100*visible/area}
    }
  }
}
process.stdout.write(JSON.stringify(results))
