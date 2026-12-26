import test from 'node:test'
import assert from 'node:assert/strict'
import {aggregate,csv} from '../src/summary.js'
const rows=[
 {departmentId:'3',departmentName:'内科',weekStart:'2026-12-21',totalCount:4,cancelledCount:1},
 {departmentId:'4',departmentName:'外科',weekStart:'2026-12-21',totalCount:1,cancelledCount:0},
 {departmentId:'3',departmentName:'内科',weekStart:'2026-12-28',totalCount:5,cancelledCount:3}
]
test('用总取消量和预约量计算加权比例',()=>{
  assert.equal(aggregate(rows,'all')[0].rate,0.4)
  assert.equal(aggregate(rows,'departmentId')[0].rate,4/9)
  assert.equal(aggregate(rows,'weekStart')[0].rate,0.2)
})
test('空结果不生成统计行',()=>assert.deepEqual(aggregate([],'weekStart'),[]))
test('CSV 使用 BOM，处理引号、逗号、换行和公式前缀',()=>{
  assert.equal(csv([['内科','a,"b"'],['=1','x']]),'\uFEFF"内科","a,""b"""\r\n"\'=1","x"')
})
