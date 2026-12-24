in vec2 uv;out vec4 o;uniform sampler2D s;uniform float neg,ink,edgeA,rgb,radial,glitch,aspect,seed;uniform vec2 at;uniform vec3 inkA,inkB;
float L(vec2 u){return gam(vec3(luma(texture(s,u).rgb))).x;}
void main(){
  vec2 u=uv;if(glitch>0.){float r=hash(vec2(floor(uv.y*(10.+hash(vec2(seed,1.))*40.)),seed));u.x+=(r-.5)*step(.6,r)*glitch*.3;}
  vec2 d=(u-at);vec3 c;
  if(rgb+radial>0.001){c=vec3(0);vec3 w=vec3(0);const int N=18;float j=hash(gl_FragCoord.xy+seed);for(int i=0;i<N;i++){float k=(float(i)+j)/float(N)-.5;vec3 m=clamp(vec3(1.-abs(k*2.+.9)*1.1,1.-abs(k*2.)*1.3,1.-abs(k*2.-.9)*1.1),0.,1.)+.02;if(rgb<.001)m=vec3(1);vec2 v=u-d*(k*(rgb*.10+radial*.35)+radial*.05);c+=texture(s,v).rgb*m;w+=m;}c/=w;}
  else c=texture(s,u).rgb;
  if(edgeA>0.){vec2 x=vec2(1.6/float(textureSize(s,0).x),0.),y=vec2(0.,1.6/float(textureSize(s,0).y));
    vec3 gx=gam(texture(s,u+x).rgb)-gam(texture(s,u-x).rgb),gy=gam(texture(s,u+y).rgb)-gam(texture(s,u-y).rgb);vec3 g=sqrt(gx*gx+gy*gy);c=mix(c,lin(clamp(g*2.6,0.,1.4)),edgeA);}
  if(ink>0.){float l=L(u);float b=textureLod(s,u,0.).a*0.+l;float loc=0.;for(int i=0;i<8;i++){float a=float(i)*.785;loc+=L(u+.05*vec2(cos(a)/aspect,sin(a)));}loc/=8.;float k=smoothstep(-.02,.045,b-mix(.42,loc,.6)+.05*(fbm(uv*vec2(aspect,1.)*38.)-.5));c=mix(c,mix(inkA,inkB,k),ink);}
  if(neg>0.){vec3 g=gam(clamp(c,0.,1.));vec3 n=lin(1.-g);c=mix(c,n,neg);}
  o=vec4(c,1);
}
