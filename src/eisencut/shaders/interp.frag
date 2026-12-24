in vec2 uv;out vec4 o;uniform sampler2D a,b,fa,fb;uniform float f;uniform int mode;
void main(){
  if(mode==0){o=mix(texture(a,uv),texture(b,uv),f);return;}
  vec2 u=texture(fa,uv).xy,v=texture(fb,uv).xy;
  // approximate the flow at time f, then pull from both ends
  vec2 f0=-(1.-f)*f*u+f*f*v, f1=(1.-f)*(1.-f)*u-f*(1.-f)*v;
  vec4 A=texture(a,uv+f0),B=texture(b,uv+f1);
  float bad=smoothstep(.10,.42,length(gam(A.rgb)-gam(B.rgb)));
  vec4 m=mix(A,B,f), n=f<.5?A:B;
  o=mix(m,n,bad);
}
