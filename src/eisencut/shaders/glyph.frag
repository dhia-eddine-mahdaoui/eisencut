in vec2 t;in vec4 c;in vec4 f;flat in vec4 b;out vec4 o;uniform sampler2D atlas,figure;uniform float outline,only;
// f: x blur radius (uv), yz smear vector (uv), w alpha; c.a: 1 for a solid letter, below that the width of its outline in 64 atlas pixels
float S(vec2 u){return (u.x<b.x||u.y<b.y||u.x>b.z||u.y>b.w)?0.:texture(atlas,u).r;}
void main(){
  vec2 sz=vec2(textureSize(atlas,0)),px=1./sz;float a=0.,ring=c.a<.99?max(outline,c.a*64.):outline;
  if(f.x<px.x*.5&&length(f.yz)<px.x)a=S(t);
  else{const int N=28;float j=hash(gl_FragCoord.xy);float L=log2(max(1.,max(f.x,length(f.yz)*.5)/px.x/3.5));
    for(int i=0;i<N;i++){float k=(float(i)+j)/float(N);float g=2.39996*float(i);vec2 u=t+f.x*sqrt(k)*vec2(cos(g),sin(g))*vec2(1.,sz.x/sz.y)+f.yz*(fract(k*7.)-.5);
      a+=(u.x<b.x||u.y<b.y||u.x>b.z||u.y>b.w)?0.:textureLod(atlas,u,L).r;}a/=float(N);}
  if(ring>0.){float d=0.;for(int i=0;i<12;i++){float g=float(i)*.5236;d=max(d,S(t+px*ring*vec2(cos(g),sin(g))));}a=clamp(d-a,0.,1.);}
  if(only>0.)a*=smoothstep(.35,.9,texelFetch(figure,ivec2(gl_FragCoord.xy),0).a);      // the outline that continues over a figure
  a*=f.w;o=vec4(lin(c.rgb),1.)*a;
}
