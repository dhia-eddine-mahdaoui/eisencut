in vec2 uv;out vec4 o;uniform sampler2D s,bloom,wide;
uniform float bloomA,halA,grain,vig,ca,dust,ember,leak,aspect,t,seed,black,white,expo,flare;uniform vec2 bars,at;uniform vec3 halC,partC,whiteC;uniform float H;
vec3 aces(vec3 x){return x;}
float parts(vec2 P,float sc,float sp,float seedp,float sz,out float tw){
  vec2 q=P*sc+vec2(t*sp*.35+seedp*3.,-t*sp);q.x+=.35*sin(q.y*.9+t*.7+seedp);vec2 i=floor(q),f=fract(q);vec2 r=hash2(i+seedp*17.);float on=step(.62,hash(i+seedp+5.));
  float d=length(f-.2-.6*r);float s=sz*(.4+hash(i+3.));tw=.55+.45*sin(t*(2.+5.*r.x)+r.y*6.28);return on*smoothstep(s,s*.25,d);}
void main(){
  vec2 c=uv-.5;float r2=dot(c*vec2(aspect,1.),c*vec2(aspect,1.));vec3 x;
  if(ca>0.){vec2 d=c*ca*.014*(.3+r2*2.);x=vec3(texture(s,uv+d).r,texture(s,uv).g,texture(s,uv-d).b);}else x=texture(s,uv).rgb;
  vec3 b=texture(bloom,uv).rgb,w=texture(wide,uv).rgb;
  x+=b*bloomA;x+=halC*luma(w)*halA;
  if(flare>0.){vec3 f=vec3(0);for(int i=0;i<24;i++){float k=(float(i)-11.5)/11.5;f+=texture(bloom,vec2(uv.x+k*.42,uv.y+(at.y-uv.y)*0.)).rgb*exp(-3.*k*k);}x+=f/24.*vec3(.45,.7,1.35)*flare*1.7;}
  x*=exp2(expo);
  vec2 P=c*vec2(aspect,1.);float tw,a;
  if(dust>0.){vec3 d=vec3(0);a=parts(P,9.,.18,1.,.045,tw);d+=a*tw*.35;a=parts(P,4.5,.11,2.,.07,tw);d+=a*tw*.16;a=parts(P,2.1,.07,3.,.13,tw);d+=a*tw*.05;x+=d*dust*partC*(.25+luma(w)*2.5);}
  if(ember>0.){vec3 d=vec3(0);a=parts(P*vec2(1.,.75),13.,1.5,4.,.05,tw);d+=a*tw*1.6;a=parts(P*vec2(1.,.7),6.5,1.1,5.,.06,tw);d+=a*tw*1.5;a=parts(P*vec2(1.,.6),2.6,.9,6.,.12,tw);d+=a*tw*.28;x+=d*ember*vec3(2.2,.72,.16)*partC;}
  if(leak>0.){float n=fbm(vec2(uv.x*1.2+t*.13,uv.y*.7-t*.05+seed*0.));float e=pow(max(0.,1.-min(uv.x+.25*n,1.-uv.x+.35*n)*2.1),2.);x+=leak*e*mix(vec3(1.,.28,.06),vec3(1.,.7,.3),n)*.55;}
  x*=1.-vig*smoothstep(.12,1.15,r2*(1.25/max(.5,aspect*.6)));
  x=x*(1.+white*7.)+whiteC*pow(white,5.)*2.2+b*white*.25;x*=1.-black;
  vec3 g=gam(x);g=mix(g,vec3(.8)+.2*(1.-exp(-(g-.8)/.2)),step(.8,g));
  if(grain>0.){vec2 gp=gl_FragCoord.xy*(1080./H)/1.35;float n=noise(gp+hash2(vec2(seed,seed+1.))*900.)+noise(gp*1.9+hash2(vec2(seed+2.,seed))*700.)-1.;float l=luma(g);g+=n*grain*.13*(1.-abs(l-.42)*1.1);}
  float bw=bars.x;if(uv.y<bw||uv.y>1.-bw)g=vec3(0);if(uv.x<bars.y||uv.x>1.-bars.y)g=vec3(0);
  g+=(hash(gl_FragCoord.xy+seed*13.)-.5)/255.;o=vec4(clamp(g,0.,1.),1);
}
