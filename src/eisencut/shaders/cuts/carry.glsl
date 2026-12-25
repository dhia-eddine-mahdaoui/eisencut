// the next figure walks into the old scene, then brings its own world
// dur=.85 before=.62 family=figure figure=2 needs=figure_in without=whip dir=up
vec3 cut(vec2 uv,float p){
  float j=dither();vec3 back=vec3(0.);vec4 f=vec4(0.);float sh=0.;const int N=16;vec2 d=dir;
  float tone=0.,own=0.;for(int i=0;i<9;i++){vec2 g=vec2(float(i%3),float(i/3))*.3+.2;tone+=luma(A(g))/9.;vec4 w=FB(g);own+=luma(w.rgb)/9.;}
  for(int i=0;i<N;i++){
    float q=clamp(p+((float(i)+j)/float(N)-.5)*dp,0.,1.);
    float x=clamp(q/(mid*.97),0.,1.),e=exp(-6.4*x)*(1.-pow(x,3.));       // arrives fast, comes to rest just before the cut
    vec2 u=cam(uv,vec2(.5,.6),-d*e*1.12,1.+.16*e,.05*e*(d.x-d.y));
    f+=FB(u)*within(u,uv);
    sh+=FB(cam(uv,vec2(.5,.6),-d*e*1.12+vec2(.012,.02),(1.+.16*e)*1.03,0.)).a;
    back+=A(fold(cam(uv,vec2(.5),d*(-.05)*(1.-e),1.+.07*x,0.)));
  }
  back/=float(N);f/=float(N);sh/=float(N);
  float x=clamp(p/mid,0.,1.);back*=1.-.28*x;back*=1.-.45*sh*(1.-f.a);
  float same=clamp((tone+.03)/(own/.35+.03),.55,1.5);f.rgb*=mix(same,1.,smoothstep(.55,1.,x));          // lit like the place it stands in, until its own light comes
  vec3 c=over(back,f);
  // its world opens from behind it, within a few frames
  float r=length((uv-boxB.xy)*vec2(aspect,1.));float y=(p-mid)/(1.-mid);float R=y*3.4*(.6+.4*aspect);float k=y<=0.?0.:smoothstep(R+.02,R-.45,r);
  vec3 b=B(fold(cam(uv,boxB.xy,vec2(0.),1.+.05*pow(1.-clamp(y,0.,1.),3.),0.)));
  c=mix(c,b,k);return c*(1.+.55*exp(-7.*max(y,0.))*step(0.,y)*(1.-FB(uv).a));}
