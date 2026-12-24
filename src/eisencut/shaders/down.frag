in vec2 uv;out vec4 o;uniform sampler2D s;uniform float thr;uniform int first;
void main(){vec2 p=1./vec2(textureSize(s,0));vec4 c=vec4(0);
  if(first==2){c=texture(s,uv+p*vec2(1,1))+texture(s,uv+p*vec2(-1,1))+texture(s,uv+p*vec2(1,-1))+texture(s,uv+p*vec2(-1,-1));c*=2.;}   // straight to quarter size
  else{c+=texture(s,uv)*4.;c+=texture(s,uv+p*vec2(1,1))+texture(s,uv+p*vec2(-1,1))+texture(s,uv+p*vec2(1,-1))+texture(s,uv+p*vec2(-1,-1));}
  c/=8.;
  if(first>0){float l=max(c.r,max(c.g,c.b));c.rgb*=smoothstep(thr*.6,thr*1.5+.05,l);c.rgb=min(c.rgb,vec3(6.));}
  o=c;}
