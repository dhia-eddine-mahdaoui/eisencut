in vec2 t;in vec4 c;in vec4 f;flat in vec4 b;out vec4 o;uniform sampler2D atlas;uniform float outline;
// f: x blur radius (uv), yz smear vector (uv), w alpha
float S(vec2 u){return (u.x<b.x||u.y<b.y||u.x>b.z||u.y>b.w)?0.:texture(atlas,u).r;}
void main(){
  vec2 px=1./vec2(textureSize(atlas,0));float a=0.;
  if(f.x<px.x*.5&&length(f.yz)<px.x){a=S(t);}
  else{const int N=28;float j=hash(gl_FragCoord.xy);float L=log2(max(1.,max(f.x,length(f.yz)*.5)/px.x/3.5));
    for(int i=0;i<N;i++){float k=(float(i)+j)/float(N);float g=2.39996*float(i);vec2 u=t+f.x*sqrt(k)*vec2(cos(g),sin(g))*vec2(1.,float(textureSize(atlas,0).x)/float(textureSize(atlas,0).y))+f.yz*(fract(k*7.)-.5);
      a+=(u.x<b.x||u.y<b.y||u.x>b.z||u.y>b.w)?0.:textureLod(atlas,u,L).r;}a/=float(N);}
  if(outline>0.){float d=0.;for(int i=0;i<12;i++){float g=float(i)*.5236;d=max(d,S(t+px*outline*vec2(cos(g),sin(g))));}a=clamp(d-a,0.,1.);}
  a*=f.w;o=vec4(lin(c.rgb)*c.a,c.a)*a;
}
