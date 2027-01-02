// Visible places where a garment layer that sits under another at rest ends up in front of it.
const J=JSON.parse(require('fs').readFileSync(0,'utf8'));const un=(s,T=Float32Array)=>new T(Uint8Array.from(Buffer.from(s,'base64')).buffer)
const W=384,S=W/J.span
function proj(v,[yaw,tilt]){const a=yaw*Math.PI/180,b=tilt*Math.PI/180,c=Math.cos(a),s=Math.sin(a),cp=Math.cos(b),sp=Math.sin(b),p=new Float32Array(v.length)
 for(let i=0;i<v.length;i+=3){const x=v[i],y=v[i+1],z=v[i+2]-80,d=x*s+y*c;p[i]=W/2+S*(x*c-y*s);p[i+1]=W/2-S*(z*cp-d*sp);p[i+2]=d*cp+z*sp}return p}
function ras(p,f,cull){const D=new Float32Array(W*W).fill(-Infinity),F=new Int32Array(W*W).fill(-1)
 for(let i=0;i<f.length;i+=3){const a=f[i]*3,b=f[i+1]*3,k=f[i+2]*3,x=p[a],y=p[a+1],ex=p[b]-x,ey=p[b+1]-y,fx=p[k]-x,fy=p[k+1]-y,d=ex*fy-ey*fx;if(Math.abs(d)<1e-7||(cull&&d<0))continue
  const l=Math.max(0,Math.ceil(Math.min(x,p[b],p[k]))),r=Math.min(W-1,Math.floor(Math.max(x,p[b],p[k]))),t=Math.max(0,Math.ceil(Math.min(y,p[b+1],p[k+1]))),q=Math.min(W-1,Math.floor(Math.max(y,p[b+1],p[k+1])))
  for(let R=t;R<=q;R++)for(let C=l;C<=r;C++){const u=((C-x)*fy-(R-y)*fx)/d,v=((R-y)*ex-(C-x)*ey)/d;if(u<0||v<0||u+v>1)continue;const h=(1-u-v)*p[a+2]+u*p[b+2]+v*p[k+2],j=R*W+C;if(h>D[j]){D[j]=h;F[j]=i/3}}}return[D,F]}
const P=J.pieces.map(m=>({...m,f:un(m.faces,Uint16Array)})),body=un(J.bodyFaces,Uint16Array),bodyShown=J.bodyShown!==false,res={}
// under[v][a][b][face]=1 when the face centre of a lies 0.05 to 4 units behind b at rest in that view
const under={}
for(const[v,A]of Object.entries(J.views)){const pr=P.map(m=>proj(un(m.rest),A)),D=pr.map((p,i)=>ras(p,P[i].f,!P[i].double)[0]);under[v]=P.map((m,a)=>P.map((_,b)=>{if(a===b)return null;const o=new Uint8Array(m.f.length/3),p=pr[a];for(let i=0;i<o.length;i++){let x=0,y=0,z=0;for(let k=0;k<3;k++){const q=m.f[3*i+k]*3;x+=p[q]/3;y+=p[q+1]/3;z+=p[q+2]/3}const j=Math.round(y)*W+Math.round(x),g=D[b][j]-z;o[i]=g>.05&&g<4?1:0}return o}))}
for(const[l,fr]of Object.entries(J.frames)){const r=res[l]={};for(const[v,A]of Object.entries(J.views)){const skin=bodyShown?ras(proj(un(fr.body),A),body,true)[0]:null,e=r[v]={}
 for(const[ver,g]of Object.entries(fr.g)){const X=P.map((m,i)=>ras(proj(un(g[i]),A),m.f,!m.double));let area=0,inv=0,tot=0,near=0,deep=0;const pair={},zs=[0,0,0]
  for(let j=0;j<W*W;j++){let t=-1;for(let i=0;i<P.length;i++)if(X[i][0][j]>(t<0?-Infinity:X[t][0][j]))t=i;if(t<0)continue;tot++;if(bodyShown){const q=skin[j]-X[t][0][j];if(q>0){if(q<=2)near++;else deep++;continue}}area++
   let hit=-1;for(let b=0;b<P.length;b++)if(b!==t&&under[v][t][b][X[t][1][j]]){const q=X[t][0][j]-X[b][0][j];if(q>.02&&q<6){hit=b;break}}
   if(hit>=0){inv++;const k=t+'>'+hit;pair[k]=(pair[k]||0)+1;const h=80+(W/2-Math.floor(j/W))/S;zs[h>97?0:h>85?1:2]++}}
  e[ver]={tot,near,deep,area,inv,pair,zs}}}}
process.stdout.write(JSON.stringify(res))
