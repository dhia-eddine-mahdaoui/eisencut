in vec2 uv;out vec4 o;uniform sampler2D s,fig,near,far;uniform int stage;
// Paints a figure out of a picture. Stage 0 keeps only what is certainly background, weighted by its alpha;
// blurring that spreads the surroundings into the hole, and stage 1 puts them there.
float solid(vec2 u){vec2 q=1.6/vec2(textureSize(fig,0));float a=texture(fig,u).a;
  for(int i=0;i<8;i++){float k=float(i)*.7854;a=max(a,texture(fig,u+q*2.2*vec2(cos(k),sin(k))).a);a=max(a,texture(fig,u+q*5.*vec2(cos(k+.4),sin(k+.4))).a*.9);}return smoothstep(.02,.35,a);}
void main(){float m=solid(uv);
  if(stage==0){float w=1.-m;o=vec4(texture(s,uv).rgb*w,w);return;}
  vec4 a=texture(near,uv),b=texture(far,uv);vec3 c=mix(b.rgb/max(b.a,1e-3),a.rgb/max(a.a,1e-3),smoothstep(.12,.6,a.a));
  o=vec4(mix(texture(s,uv).rgb,c,m),1.);}
