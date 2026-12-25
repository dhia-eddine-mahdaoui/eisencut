in vec2 uv;out vec4 o;
uniform sampler2D src;uniform mat3 M0,M1,M2;uniform float aspect,seed;uniform int taps,edge,mode;
uniform float defocus,mirrorBlur;uniform vec4 tintw;               // tintw: flat colour and its weight (white silhouettes)
uniform float ex,con,piv,sat,temp,tint,lift,crisp;uniform vec3 shA,hiA;uniform float split;
uniform vec3 d0,d1,d2;uniform float duo;uniform float hue;uniform float bgdim,bgduo;uniform vec3 bgcol;uniform float bgmix;uniform vec4 rim;
uniform vec4 clipr;uniform float alpha;
uniform float curved;uniform vec3 cv0,cv1,cv2,cv3,cv4,cv5,cv6,cv7;      // a measured grade: what red, green and blue become, at eight even steps from black to white
vec3 curve(vec3 c){
  vec3 K[8]=vec3[8](cv0,cv1,cv2,cv3,cv4,cv5,cv6,cv7);vec3 q=clamp(c,0.,1.)*7.,r;
  for(int j=0;j<3;j++){int k=min(int(q[j]),6);r[j]=mix(K[k][j],K[k+1][j],q[j]-float(k));}
  return r+max(c-1.,0.);
}
vec3 grade(vec3 c){
  c*=exp2(ex);c*=vec3(1.+.18*temp+.05*tint,1.-.09*tint,1.-.2*temp+.05*tint);
  c=gam(c);
  
  vec3 k=clamp(c,0.,1.);vec3 up=1.-(1.-piv)*pow((1.-k)/(1.-piv),vec3(1.+con*.75));vec3 dn=piv*pow(k/piv,vec3(1.+con));c=mix(dn,up,step(piv,k))+max(c-1.,0.);
  float l=luma(c);c=mix(vec3(l),c,sat);
  if(abs(hue)>.001){float a=hue*6.28318;vec3 k=vec3(.57735);c=c*cos(a)+cross(k,c)*sin(a)+k*dot(k,c)*(1.-cos(a));}
  l=clamp(luma(c),0.,1.);
  c+=split*(shA*(1.-smoothstep(0.,.6,l))+hiA*smoothstep(.35,1.,l));
  vec3 g=l<.5?mix(d0,d1,smoothstep(0.,.5,l)):mix(d1,d2,smoothstep(.5,1.,l));
  c=mix(c,g,duo);
  if(curved>.5)c=curve(c);
  c=lift+c*(1.-lift);
  return lin(c);
}
void main(){
  vec2 P=vec2((uv.x-.5)*aspect,uv.y-.5);
  if(uv.x<clipr.x||uv.x>clipr.z||uv.y<clipr.y||uv.y>clipr.w){o=vec4(0);return;}
  float j=fract(hash(gl_FragCoord.xy+seed*61.)+0.);
  vec4 s=vec4(0);float W=0.;vec2 ts=vec2(textureSize(src,0));
  for(int i=0;i<taps;i++){
    float t=(float(i)+j)/float(taps);if(taps==1)t=.5;
    mat3 M=M0*((1.-t)*(1.-2.*t))+M1*(4.*t*(1.-t))+M2*(t*(2.*t-1.));
    float a=2.39996*(float(i)+j*6.);float r=defocus*sqrt((float(i)+.5)/float(taps));
    vec3 q=M*vec3(P+r*vec2(cos(a),sin(a)),1.);vec2 u=q.xy;
    float in_=1.;
    if(edge==1){vec2 e=step(vec2(0),u)*step(u,vec2(1));in_=e.x*e.y;}
    float lod=0.;if(defocus>.003)lod=log2(max(1.,defocus*ts.y/sqrt(float(taps))*1.2));
    vec4 c=defocus>.003?textureLod(src,u,lod):texture(src,u);
    vec3 l=c.rgb;float w=1.+defocus*30.*smoothstep(.55,1.,luma(l));   // bright points bloom into discs
    s+=vec4(l*in_,c.a*in_)*w;W+=w;
  }
  s/=W;float cov=1.;
  if(edge==1){vec3 q=M1*vec3(P,1.);vec2 e=smoothstep(vec2(0),vec2(.002),q.xy)*smoothstep(vec2(0),vec2(.002),1.-q.xy);cov=e.x*e.y;}
  if(crisp>0.&&taps<6&&defocus<.002){vec2 q=(M1*vec3(P,1.)).xy;vec3 bl=textureLod(src,q,1.6).rgb;vec3 b2=textureLod(src,q,3.6).rgb;s.rgb=max(s.rgb+clamp(crisp*(s.rgb-bl)*.8+crisp*.2*(s.rgb-b2),-.3*s.rgb-.02,.35*s.rgb+.02),0.);}
  vec3 c=grade(s.rgb);float m=smoothstep(.08,.92,s.a);
  if(mode==1){c=c*(1.+4.*tintw.a)+tintw.rgb*tintw.a*tintw.a;o=vec4(c*m,m)*alpha;return;}
  if(mode==0){
    float dimmed=1.-bgdim;vec3 b=c*dimmed;float l=clamp(gam(vec3(luma(c))).x,0.,1.);
    b=mix(b,lin(l<.5?mix(d0,d1,l*2.):mix(d1,d2,l*2.-1.))*dimmed,bgduo);b=mix(b,bgcol,bgmix);
    if(bgdim+bgduo+bgmix>0.)c=mix(b,c,m);
    if(rim.a>0.){vec2 q=(M1*vec3(P,1.)).xy;float g=textureLod(src,q,5.).a*.6+textureLod(src,q,6.5).a*.4;c+=rim.rgb*rim.a*g*(1.-m)*1.6;}
  }
  c=c*(1.+4.*tintw.a)+tintw.rgb*tintw.a*tintw.a;
  if(mode==3){o=vec4(c*m,m)*cov*alpha;return;}                       // a layer with its own transparency
  o=vec4(c,1.)*cov*alpha;
}
