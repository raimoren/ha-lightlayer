const fs=require('node:fs'),path=require('node:path');
const base=path.join(__dirname,'../custom_components/lightlayer/frontend');
module.exports=function panelTestSource(filename=path.join(base,'panel.js')){
 const extras=['switch-catalog-view.js','light-wizard.js','entity-manager-view.js','panel-actions.js','guided-view.js', 'connections-view.js', 'schedule-chart.js','panel-help.js'].map(name=>fs.readFileSync(path.join(base,name),'utf8').replace(/export function /g,'function '));
 return extras.join('\n')+'\n'+fs.readFileSync(filename,'utf8').replace(/^import.*\n/gm,'');
};
