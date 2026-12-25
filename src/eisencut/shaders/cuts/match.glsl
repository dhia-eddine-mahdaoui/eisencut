// match cut: one subject takes the exact place and size of the other
// dur=.6 before=.5 family=match needs=pair without=cut
// Both pictures are held so that what is looked at (eyes, a head, a figure) never moves; everything round it changes.
vec2 place(vec2 u,vec4 own,vec4 now){vec2 q=(u-now.xy)*vec2(aspect,1.);float r=now.w-own.w,s=sin(r),k=cos(r);q=vec2(k*q.x+s*q.y,k*q.y-s*q.x)*own.z/now.z;return own.xy+q/vec2(aspect,1.);}
vec3 cut(vec2 uv,float p){
  float x=p<mid?.5*pow(p/mid,2.6):1.-.5*pow((1.-p)/(1.-mid),2.6);vec4 now=vec4(mix(boxA.xy,boxB.xy,x),exp(mix(log(boxA.z),log(boxB.z),x)),mix(boxA.w,boxB.w,x));
  float d=length((uv-now.xy)*vec2(aspect,1.));float k=smoothstep(0.,.17,p-mid+.075+.05*(1.-exp(-d*d*9.))-.02);
  vec3 a=A(fold(place(uv,boxA,now))),b=B(fold(place(uv,boxB,now)));return mix(a,b,k);}
