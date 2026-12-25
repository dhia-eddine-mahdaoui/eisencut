// A picture hanging in space: cut out or framed, with its shadow, its light and its movement.
in vec2 uv;out vec4 o;
uniform sampler2D src;uniform mat3 M0,M1,M2;uniform float aspect,seed;uniform int taps,key,style;
uniform vec2 box;uniform vec4 part,shadow;uniform vec3 keyc,bcol,gcol;uniform float soft,radius,border,alpha,defocus,glow;
uniform float ex,con,sat,temp,sharp;
float sdf(vec2 X,vec2 h,float r){vec2 q=abs(X)-h+r;return min(max(q.x,q.y),0.)+length(max(q,0.))-r;}
vec2 to(mat3 M,vec2 P){vec3 q=M*vec3(P,1.);return q.z>0.?q.xy/q.z:vec2(1e5);}
float share(vec3 c){                                                 // how much of the background's colour is mixed into this point
  vec3 k=lin(keyc),hi=step(vec3(.5*max(k.r,max(k.g,k.b))),k);float K=dot(hi,vec3(1));if(K>2.5)return 0.;
  vec3 hk=mix(vec3(9),k,hi),lk=mix(k,vec3(0),hi),hc=mix(vec3(9),c,hi),lc=mix(c,vec3(0),hi);float a=min(hk.r,min(hk.g,hk.b))-max(lk.r,max(lk.g,lk.b));
  return a<.08?0.:clamp((min(hc.r,min(hc.g,hc.b))-max(lc.r,max(lc.g,lc.b)))/a,0.,1.);
}
float held(vec4 c){                                                  // how solid the picture is here
  vec3 g=gam(c.rgb);
  if(key==1)return smoothstep(0.,max(soft,.02),max(g.r,max(g.g,g.b))-.02);
  if(key==2)return smoothstep(0.,max(soft,.02),1.-min(g.r,min(g.g,g.b))-.02);
  if(key==3){float d=distance(g-luma(g),keyc-luma(keyc))+.35*distance(g,keyc);return min(smoothstep(.12,.12+max(soft,.03),d),1.15*(1.-share(c.rgb)));}
  return smoothstep(.06,.94,c.a);
}
vec3 wood(vec2 X,vec2 a,int s,vec3 col){                             // the frame around it, lit from the upper left
  bool side=a.x>a.y;float q=clamp(max(a.x,a.y)/border,0.,1.);vec2 n=side?vec2(sign(X.x),0.):vec2(0.,sign(X.y));float along=side?X.y:X.x;
  if(s==0)return col;
  if(s==3)return col*(.93+.07*fbm(X*160.));
  float k=border*1.15,mid=smoothstep(.22,.4,q)*(1.-smoothstep(.62,.8,q));
  float sl=1.9*cos(q*PI*1.02+.15)+2.6*(smoothstep(.10,.14,q)-smoothstep(.16,.21,q))-2.4*(smoothstep(.80,.84,q)-smoothstep(.88,.93,q));vec2 t=vec2(0);
  if(s==1){float w=along/k*2.*PI;t=mid*vec2(1.5*sin(q*14.+cos(w)*2.2),1.5*cos(w*2.+q*9.));}
  vec3 N=normalize(vec3(-(n*(sl+t.x)+(side?vec2(0,1):vec2(1,0))*t.y),1.4));N=normalize(N+.10*(vec3(noise(X*230.),noise(X*230.+9.),.5)-.5));
  vec3 L=normalize(vec3(-.45,-.65,.75));float d=max(dot(N,L),0.),sp=pow(max(dot(N,normalize(L+vec3(0,0,1))),0.),s==1?22.:40.);
  vec3 base=s==1?mix(vec3(.035,.015,.004),vec3(.62,.36,.10),d*d*1.15):mix(vec3(.012,.006,.004),vec3(.16,.075,.035),d)*(.7+.6*fbm(vec2(along*14.,q*9.+along*3.)));
  base*=1.-.55*smoothstep(.9,1.,q)-.6*(1.-smoothstep(0.,.07,q));return base*mix(vec3(1),col*1.4,.0)+sp*(s==1?vec3(.95,.72,.34):vec3(.16,.13,.1));
}
vec4 look(vec2 X,float px,float lod){                                // colour times cover
  vec2 h=box*.5,a=abs(X)-h;float d=sdf(X,h+border,radius*min(h.x,h.y)+(radius>0.?border:0.));float cov=1.-smoothstep(-px,px,d);if(cov<=0.)return vec4(0);
  vec2 u=X/box+.5;u=mix(part.xy,part.zw,clamp(u,0.,1.));vec4 c=lod>0.?textureLod(src,u,lod):texture(src,u);
  float m=held(c);vec3 k=c.rgb;
  if(key==1)k=max(k,0.);else if(key==2)k=max(k-(1.-m),0.)/max(m,.02);
  else if(key==3){float q=min(share(k),.97);k=max(k-q*lin(keyc),0.)/(1.-q);}
  else if(sharp>0.&&lod<=0.){vec3 b=textureLod(src,u,1.6).rgb;k=max(k+clamp(sharp*(k-b)*.8,-.3*k-.02,.35*k+.02),0.);}
  k*=exp2(ex);k*=vec3(1.+.18*temp,1.,1.-.2*temp);vec3 g=gam(k);g=(g-.45)*(1.+con)+.45;g=mix(vec3(luma(g)),g,sat);k=lin(max(g,0.));
  vec4 r=vec4(k*m,m);
  if(border>0.){float e=smoothstep(-px,px,max(a.x,a.y));vec3 w=wood(X,a,style,bcol);r=mix(r,vec4(w,1.),e);if(style==1||style==2)r.rgb*=1.-.45*(1.-e)*smoothstep(-border*.35,0.,max(a.x,a.y));}
  return r*cov;
}
void main(){
  vec2 P=vec2((uv.x-.5)*aspect,uv.y-.5);vec2 X=to(M1,P);float px=clamp(max(length(dFdx(X)),length(dFdy(X)))*.7,1e-5,.2);
  vec2 ts=vec2(textureSize(src,0))*abs(part.zw-part.xy)/box;float j=hash(gl_FragCoord.xy+seed*61.);vec4 s=vec4(0);
  for(int i=0;i<taps;i++){
    float t=taps==1?.5:(float(i)+j)/float(taps);mat3 M=M0*((1.-t)*(1.-2.*t))+M1*(4.*t*(1.-t))+M2*(t*(2.*t-1.));
    float a=2.39996*(float(i)+j*6.),r=defocus*sqrt((float(i)+.5)/float(taps));vec2 Y=to(taps==1?M1:M,P+r*vec2(cos(a),sin(a)));if(Y.x>1e4)continue;
    s+=look(Y,px,defocus>.002?max(.01,log2(max(1.,defocus*ts.y/sqrt(float(taps))*1.6))):0.);
  }
  s/=float(taps);bool cut=key!=0||sharp<-.5;
  if(shadow.w>0.||glow>0.){
    vec2 h=box*.5+border;float l=log2(max(1.,ts.y*max(shadow.z,.004)*.8));
    #define SOLID(Y,L) held(textureLod(src,mix(part.xy,part.zw,clamp((Y)/box+.5,0.,1.)),L))*(1.-smoothstep(0.,.02,sdf(Y,box*.5,0.)))
    float under=0.;vec2 Y=X-shadow.xy;
    if(!cut)under=1.-smoothstep(-shadow.z,shadow.z,sdf(Y,h,radius*min(h.x,h.y)));
    else for(int i=0;i<12;i++){float a=2.39996*float(i),r=shadow.z*sqrt((float(i)+.5)/12.);under+=SOLID(Y+r*vec2(cos(a),sin(a)),l*.6)/12.;}
    float g=0.;if(glow>0.){if(!cut)g=exp(-max(sdf(X,h,0.),0.)*22.);else{float W=0.;for(int i=0;i<28;i++){float a=2.39996*(float(i)+j),q=(float(i)+j)/28.,w=exp(-3.5*q);g+=w*SOLID(X+.17*q*vec2(cos(a),sin(a)),log2(max(1.,ts.y*(.008+.03*q))));W+=w;}g=g/W;g*=g*(1.6-.6*g);}}
    s=s+(1.-s.a)*vec4(0,0,0,under*shadow.w);s.rgb+=gcol*g*glow*(1.-.7*s.a);
  }
  if(any(isnan(s))||any(isinf(s)))s=vec4(0);o=s*alpha;
}
