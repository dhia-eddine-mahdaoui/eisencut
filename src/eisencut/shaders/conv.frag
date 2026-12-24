in vec2 uv;out vec4 o;uniform sampler2D py,pu,pv,pm;uniform int full,b709,hasm;
void main(){float y=texture(py,uv).r,u=texture(pu,uv).r-.50196,v=texture(pv,uv).r-.50196;
  if(full==0){y=(y-.06275)*1.16438;u*=1.13839;v*=1.13839;}
  vec3 c=b709==1?vec3(y+1.5748*v,y-.1873*u-.4681*v,y+1.8556*u):vec3(y+1.402*v,y-.3441*u-.7141*v,y+1.772*u);
  o=vec4(lin(clamp(c,0.,1.)),hasm==1?texture(pm,uv).r:hasm==2?0.:1.);}
