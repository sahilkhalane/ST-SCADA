import {expect,it} from 'vitest'
import {normalize,route,groups,dimension,subscriptions} from './library'
import type {Diagram,Widget} from '../../types'
it('keeps legacy layout and size',()=>{
 const kinds=['gauge','value','bar','indicator']
 const doc=normalize({bg_width:0,bg_height:0,bg_opacity:0,widgets:kinds.map(kind=>({kind,x:10,y:20,size:2,tag_id:'t'}))} as Diagram)
 expect(doc.bg_width).toBe(1600)
 expect(doc.bg_opacity).toBe(0)
 expect(doc.widgets.map(w=>w.w)).toEqual(kinds.map(k=>dimension(k)[0]*2))
 expect(subscriptions(doc)).toBe('t')
})
it('reroutes a right-angle pipe on equipment movement',()=>{
 const w={x:10,y:20,w:100,h:80,kind:'pipe',id:'x'} as Widget
 expect(route(w,w,{...w,x:200,y:120})).toEqual([[60,60],[155,60],[155,160],[250,160]])
 expect(route(w,w,{...w,x:300,y:10}).at(-1)).toEqual([350,50])
 expect(Object.values(groups).flat().length).toBeGreaterThan(47)
})
