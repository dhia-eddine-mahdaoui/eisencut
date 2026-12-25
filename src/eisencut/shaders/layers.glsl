// What a transition can use besides A(uv) and B(uv).
// FA, FB: the figures alone (premultiplied, .a is the cut-out). WA, WB: the worlds without them.
// mid: where the cut lies in p. dp: how much of p the shutter is open. at, rad: what is aimed at in the leaving shot; to: in the arriving one.
// boxA, boxB: centre, height and turn of the subject in each shot.
uniform sampler2D tFA,tWA,tFB,tWB;uniform float mid,dp,rad;uniform vec2 to;uniform vec4 boxA,boxB;
vec2 fold(vec2 u){return 1.-abs(mod(u,2.)-1.);}                       // past its edge a picture goes on, mirrored
vec4 FA(vec2 u){return texture(tFA,u);}
vec4 FB(vec2 u){return texture(tFB,u);}
vec3 WA(vec2 u){return texture(tWA,u).rgb;}
vec3 WB(vec2 u){return texture(tWB,u).rgb;}
float inside(vec2 u){vec2 e=step(vec2(0.),u)*step(u,vec2(1.));return e.x*e.y;}
// like inside, but a figure that was cut off by the side of its own picture fades out there once it has moved away from that side
float within(vec2 u,vec2 v){float w=min(.09,.7*distance(u,v))+1e-4;vec2 e=smoothstep(vec2(0.),vec2(w),u)*smoothstep(vec2(0.),vec2(w),1.-u);return e.x*e.y;}
// where to look in a layer that was scaled z times and turned r round c, then moved by m
vec2 cam(vec2 u,vec2 c,vec2 m,float z,float r){vec2 q=(u-m-c)*vec2(aspect,1.);float s=sin(r),k=cos(r);q=vec2(k*q.x+s*q.y,k*q.y-s*q.x)/z;return c+q/vec2(aspect,1.);}
// one move through the cut: speeds up until mid, then settles for a long time; the speed is continuous
float go(float p){float a=4.*mid/(3.*(1.-mid)+4.*mid);p=clamp(p,0.,1.);return p<mid?a*pow(p/max(mid,1e-3),3.):1.-(1.-a)*pow((1.-p)/max(1.-mid,1e-3),4.);}
float half_(){return go(mid);}                                       // how much of it is done at the cut
float ease(float a,float b,float x){x=clamp((x-a)/(b-a),0.,1.);return x*x*x*(x*(6.*x-15.)+10.);}
float dither(){return hash(gl_FragCoord.xy+seed*91.7);}
vec3 over(vec3 back,vec4 front){return back*(1.-front.a)+front.rgb;}
