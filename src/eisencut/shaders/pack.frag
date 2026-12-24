// RGB to NV12 on the GPU, so the encoder gets exactly what it wants
in vec2 uv;out vec4 o;uniform sampler2D s;uniform int HH;
void main(){ivec2 q=ivec2(gl_FragCoord.xy);
  if(q.y<HH){o=vec4(.06275+.85882*dot(texelFetch(s,q,0).rgb,vec3(.2126,.7152,.0722)));return;}
  int x=q.x/2*2,y=(q.y-HH)*2;vec3 c=(texelFetch(s,ivec2(x,y),0).rgb+texelFetch(s,ivec2(x+1,y),0).rgb+texelFetch(s,ivec2(x,y+1),0).rgb+texelFetch(s,ivec2(x+1,y+1),0).rgb)*.25;
  o=vec4(.50196+.87843*((q.x&1)==0?dot(c,vec3(-.11457,-.38543,.5)):dot(c,vec3(.5,-.45415,-.04585))));}
