import type {Widget,Diagram} from '../../types'
export const groups:Record<string,string[]>={
 'Tanks & vessels':['Vertical tank','Horizontal tank','Storage tank','Process vessel','Mixing vessel','Boiler drum','Feedwater tank','Condensate tank'],
 'Rotating equipment':['Centrifugal pump','Water pump','Electric motor','Blower','Fan','Compressor','Agitator'],
 'Valves':['Manual valve','Control valve','Gate valve','Globe valve','Ball valve','Butterfly valve','Non-return valve'],
 'Thermal equipment':['Steam boiler','Heat exchanger','Economizer','Steam header','Condenser','Cooling tower','Deaerator','Process consumer'],
 'Instrumentation':['value','gauge','indicator','bar','Pressure indicator','Temperature indicator','Flow indicator','Level indicator','Analog gauge','Digital display','Vertical level bar','Horizontal progress bar','Status lamp','Alarm indicator','Mini trend chart','text','readout','state'],
 'Piping':['Horizontal pipe','Vertical pipe','Elbow','T-junction','pipe','Direction arrow','Animated flow indicator']
}
export const names:Record<string,string>={value:'Value box',indicator:'Indicator',bar:'Bar',gauge:'Gauge',text:'Text',pipe:'Custom pipe',readout:'Numeric reading',state:'Equipment status'}
export function dimension(k:string):[number,number]{
 if(['Boiler drum','Horizontal tank','Condensate tank','Process consumer','Heat exchanger','Deaerator'].includes(k))return [200,78]
 if(k==='Steam header'||k==='Vertical level bar'||k==='Vertical pipe')return [48,200]
 if(groups['Tanks & vessels'].includes(k))return [150,210]
 if(k==='Steam boiler')return [235,210]
 if(k==='gauge'||k==='Analog gauge')return [124,105]
 if(groups['Valves'].includes(k))return [65,60]
 if(groups['Rotating equipment'].includes(k)||groups['Thermal equipment'].includes(k))return [105,100]
 if(k==='Horizontal pipe'||k==='pipe'||k==='Animated flow indicator')return [180,26]
 if(k==='T-junction'||k==='Elbow')return [80,80]
 if(['state','readout','text'].includes(k))return [150,30]
 return [150,56]
}
export function normalize(d:Diagram):Diagram{
 return {...d,bg_width:d.bg_width||1600,bg_height:d.bg_height||900,bg_opacity:d.bg_opacity??.55,widgets:(d.widgets||[]).map(w=>{
 const [width,height]=dimension(w.kind)
 return {...w,w:w.w||width*(w.size||1),h:w.h||height*(w.size||1)}
 })}
}
export const keyFor=(w:Widget)=>[w.tag_id,w.fault,w.visible].filter(Boolean) as string[]
export const subscriptions=(d:Diagram)=>Array.from(new Set(d.widgets.flatMap(keyFor))).join(',')||'-'
export const uid=()=>crypto.randomUUID()
export const center=(w:Widget)=>[w.x+w.w/2,w.y+w.h/2]
export function route(w:Widget,from?:Widget,to?:Widget){
 if(from&&to){
 const [x1,y1]=center(from),[x2,y2]=center(to)
 if(w.vertical){
 const y=w.bend??(y1+y2)/2
 return [[x1,y1],[x1,y],[x2,y],[x2,y2]]
 }
 const x=w.bend??(x1+x2)/2
 return [[x1,y1],[x,y1],[x,y2],[x2,y2]]
 }
 const a=w.w,b=w.h
 return (w.points?.length?w.points:w.kind==='Vertical pipe'?[[a/2,0],[a/2,b]]:w.kind==='Elbow'?[[0,0],[a,0],[a,b]]:w.kind==='T-junction'?[[0,0],[a,0],[a/2,0],[a/2,b]]:[[0,b/2],[a,b/2]]).map(([x,y])=>[w.x+x,w.y+y])
}
