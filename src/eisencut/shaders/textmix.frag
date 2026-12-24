in vec2 uv;out vec4 o;uniform sampler2D scene,txt,glow;uniform int blend;uniform float glowAmt,shadow,opacity;uniform vec3 glowCol;uniform float ownGlow;
void main(){
  vec4 s=texture(scene,uv),t=texture(txt,uv)*opacity;vec4 g=texture(glow,uv)*opacity;
  vec3 c=s.rgb;
  c*=1.-shadow*clamp(texture(glow,uv+vec2(-.002,-.006)).a*opacity*1.5,0.,.85);
  c+=mix(glowCol*g.a,g.rgb,ownGlow)*glowAmt;
  if(blend==0)c=c*(1.-t.a)+t.rgb;                                  // normal
  else if(blend==1)c=c*(1.-.35*t.a)+t.rgb*(.25+.9*gam(c));         // light: picks up the picture
  else if(blend==2){vec3 v=max(t.rgb/max(t.a,1e-4)-c,0.)+max(c-t.rgb/max(t.a,1e-4),0.);c=mix(c,v,t.a);} // difference
  else c=c*(1.-t.a)+lin(clamp(1.35*gam(c)+.28,0.,1.6))*t.a*(.4+.6*t.rgb/max(t.a,1e-4));  // glass: the picture, brighter
  o=vec4(c,s.a);
}
