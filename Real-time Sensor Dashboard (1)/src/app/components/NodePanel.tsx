import { NodeData } from '../types';
import { SensorCard } from './SensorCard';
import { MapPin, AlertTriangle, CheckCircle2 } from 'lucide-react';
import { getNodeStatus } from '../utils/mockData';

interface NodePanelProps {
  node: NodeData;
}

export function NodePanel({ node }: NodePanelProps) {
  const nodeStatus = getNodeStatus(node);
  const activeSensors = Object.values(node.sensors).filter(s => s.status === 'on').length;
  const totalSensors = Object.keys(node.sensors).length;

  return (
    <div className="rounded-xl bg-zinc-950 border border-zinc-800 p-4">
      <div className="flex items-start justify-between mb-4">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <div className="text-lg text-white">Node {node.id}</div>
            {nodeStatus === 'warning' && <AlertTriangle size={18} className="text-red-400" />}
            {nodeStatus === 'safe' && <CheckCircle2 size={18} className="text-emerald-400" />}
          </div>
          <div className="flex items-center gap-2 text-sm text-zinc-500">
            <MapPin size={14} />
            <span>{node.location}</span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs text-zinc-600">Active Sensors</div>
          <div className="text-sm text-zinc-400">{activeSensors}/{totalSensors}</div>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <SensorCard type="o2" data={node.sensors.o2} />
        <SensorCard type="co2" data={node.sensors.co2} />
        <SensorCard type="humidity" data={node.sensors.humidity} />
        <SensorCard type="temperature" data={node.sensors.temperature} />
        <SensorCard type="pressure" data={node.sensors.pressure} />
        <SensorCard type="altitude" data={node.sensors.altitude} />
        <SensorCard type="microphone" data={node.sensors.microphone} />
      </div>
    </div>
  );
}
