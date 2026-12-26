export function aggregate(rows,key){
  const groups=new Map()
  for(const row of rows){
    const id=row[key]
    const g=groups.get(id)||{name:row.departmentName,total:0,cancelled:0,key:id}
    g.total+=Number(row.totalCount)
    g.cancelled+=Number(row.cancelledCount)
    groups.set(id,g)
  }
  return Array.from(groups.values(),g=>({...g,rate:g.total?g.cancelled/g.total:0}))
}
export function csv(rows){
  const quote=v=>'"'+String(v).replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"'
  return '\uFEFF'+rows.map(row=>row.map(quote).join(',')).join('\r\n')
}
