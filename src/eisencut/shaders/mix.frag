in vec2 uv;out vec4 o;uniform sampler2D A,B;uniform int kind;uniform float p,aspect,seed,soft;uniform vec2 at,dir;uniform vec3 col;
float e3(float x){x=clamp(x,0.,1.);return x*x*(3.-2.*x);}
void main(){
  vec4 a=texture(A,uv),b=texture(B,uv);vec2 P=vec2((uv.x-.5)*aspect,uv.y-.5);
  if(kind==0){o=mix(a,b,e3(p));return;}
  if(kind==1){ // luma: light arrives first
    float l=clamp(gam(vec3(luma(b.rgb))).x*.75+.25*gam(vec3(luma(a.rgb))).x,0.,1.);float k=smoothstep(0.,.35,p*1.35-(1.-l));o=mix(a,b,k);o.rgb+=b.rgb*k*(1.-k)*1.2;return;}
  if(kind==2){ // ink: runs down in uneven streaks
    float y=dir.y>=0.?uv.y:1.-uv.y;float x=uv.x*aspect+.012*sin(uv.y*21.+seed*9.);float edge=-1.;
    for(int L=0;L<3;L++){float sc=L==0?5.:L==1?11.:23.;float q=x*sc+seed*13.+float(L)*3.7;float i=floor(q);float f=fract(q);
      float len=hash(vec2(i,seed*7.+float(L)));float sp=.55+.9*hash(vec2(i+5.,seed+float(L)));float r=(f-.5)*2.;
      float e=pow(p,.55+.7*len)*(1.25+.55*sp*(L==0?.5:L==1?.8:1.))-.42*len-.06*r*r*(L==2?2.:1.)*(1.+2.*(1.-p));edge=max(edge,e-(L==2?.06:0.));}
    edge=max(edge,p*p*1.6-.3);float w=.006+.014*hash(vec2(floor(x*11.),2.));float k=1.-smoothstep(edge-w,edge+w*.2,y);
    o=mix(a,b,k);o.rgb*=1.-.6*exp(-pow((y-edge-.004)/.014,2.))*(1.-p);return;}
  if(kind==3){ // iris / portal with a refracting rim
    vec2 q=P-vec2((at.x-.5)*aspect,at.y-.5);float r=length(q);float R=pow(p,1.8)*1.35*max(aspect,1.);float w=soft*(.012+.10*R);
    float k=1.-smoothstep(R-w,R+w*.4,r);vec2 n=q/max(r,1e-4);float rim=exp(-pow((r-R)/(.012+.05*R),2.));
    vec2 du=n*rim*.11*vec2(1./aspect,1.);o=mix(texture(A,uv-du),texture(B,uv+du*.6),k);o.rgb*=1.+rim*.9*(1.-p);return;}
  if(kind==4){ // slices: tall panels land one after another, each with a flash
    float n=5.;float w0=0.;vec4 c=a*vec4(vec3(1.-.8*e3(p*2.)),1.);float x0=0.;float tot=0.;float ws[5];for(int i=0;i<5;i++){ws[i]=.6+hash(vec2(float(i),seed));tot+=ws[i];}
    for(int i=0;i<5;i++){float w=ws[i]/tot;float ord=hash(vec2(float(i)+9.,seed*3.));float q=clamp((p-ord*.5)/.34,0.,1.);
      if(uv.x>=x0&&uv.x<x0+w&&q>0.){float ez=1.-pow(1.-q,4.);float sgn=mod(float(i),2.)<1.?1.:-1.;float gapx=(.012/aspect)*(1.-e3((p-.72)/.28));float gy=.06*hash(vec2(float(i),seed+5.))*(1.-e3((p-.72)/.28));
        vec2 u=uv+vec2(0.,sgn*(1.-ez)*1.05);if(uv.x>x0+gapx&&uv.x<x0+w-gapx&&u.y>gy&&u.y<1.-gy*.7&&u.y>0.&&u.y<1.){c=texture(B,u);c.rgb=c.rgb*(1.+5.*pow(1.-q,2.))+vec3(1.5)*pow(1.-q,4.);}}
      x0+=w;}
    o=mix(c,b,smoothstep(.9,1.,p));return;}
  if(kind==5){ // film burn
    vec2 q=uv*vec2(aspect,1.)*1.3;float n=fbm(q+vec2(seed*9.+p*1.2,p*.5));float h=smoothstep(.0,.5,p)*(1.-smoothstep(.5,1.,p));
    float edge=dir.x>=0.?uv.x:1.-uv.x;float k=smoothstep(.35,.65,p*1.5-.25+(n-.5)*.8-edge*.25+.05);o=mix(a,b,k);
    float f=h*smoothstep(.75-h*.75,1.25-h*.6,n+.35*(1.-abs(edge-p)*1.6));vec3 hot=mix(col*vec3(1.,.35,.08),vec3(1.,.86,.6),smoothstep(.2,.9,f));f*=.82;o.rgb=o.rgb*(1.-.35*f)*(1.+f*1.6)+hot*f*f*1.15;return;}
  if(kind==6){ // glitch
    float s=floor(uv.y*(14.+30.*hash(vec2(seed,floor(p*9.)))));float r=hash(vec2(s,floor(p*11.)+seed));float amp=sin(p*PI);float dx=(r-.5)*step(.45,r)*.35*amp;
    float k=step(hash(vec2(s,3.+seed)),p);vec2 u=fract(uv+vec2(dx,0.));vec2 c=vec2(.018*amp,0.);
    vec4 aa=vec4(texture(A,u+c).r,texture(A,u).g,texture(A,u-c).b,1.),bb=vec4(texture(B,u+c).r,texture(B,u).g,texture(B,u-c).b,1.);o=mix(aa,bb,k);return;}
  if(kind==7){ // straight wipe with a bright seam
    vec2 d=normalize(dir+1e-5);float x=dot(P,d)/(abs(d.x)*aspect+abs(d.y))+.5;float e=p*1.1-.05;float k=1.-smoothstep(e-soft*.08-.002,e+.001,x);o=mix(a,b,k);o.rgb+=col*exp(-pow((x-e)/.012,2.))*1.4*(1.-abs(2.*p-1.));return;}
  o=p<.5?a:b;
}
