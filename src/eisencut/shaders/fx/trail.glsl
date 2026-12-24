// light streaks outward from a point
vec3 fx(vec2 uv,float e){vec3 c=vec3(0.);float W=0.;float j=hash(gl_FragCoord.xy);for(int i=0;i<20;i++){float k=(float(i)+j)/20.;vec3 s=S(at+(uv-at)*(1.-k*.42*e));float w=(1.-k);c+=s*w*(.35+1.4*smoothstep(.35,1.,luma(s)));W+=w;}return max(S(uv),c/W*1.15);}
