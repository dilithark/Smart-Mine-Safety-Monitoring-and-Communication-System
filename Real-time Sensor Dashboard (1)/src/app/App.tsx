import { useState, useEffect } from 'react';
import { NodeData } from './types';
import { generateNodeData, updateSensorValue, getNodeStatus } from './utils/mockData';
import { NodePanel } from './components/NodePanel';
import { WarningZonesAlert } from './components/WarningZonesAlert';
import { SensorSummary } from './components/SensorSummary';
import { Activity, AlertTriangle } from 'lucide-react';

export default function App() {
  const [nodes, setNodes] = useState<NodeData[]>(() =>
    Array.from({ length: 16 }, (_, i) => generateNodeData(i + 1))
  );

  useEffect(() => {
    const interval = setInterval(() => {
      setNodes(prevNodes =>
        prevNodes.map(node => ({
          ...node,
          sensors: {
            o2: updateSensorValue(node.sensors.o2),
            co2: updateSensorValue(node.sensors.co2),
            humidity: updateSensorValue(node.sensors.humidity),
            temperature: updateSensorValue(node.sensors.temperature),
            pressure: updateSensorValue(node.sensors.pressure),
            altitude: updateSensorValue(node.sensors.altitude),
            microphone: updateSensorValue(node.sensors.microphone),
          },
        }))
      );
    }, 2000);

    return () => clearInterval(interval);
  }, []);

  const totalNodes = nodes.length;
  const activeNodes = nodes.filter(n => Object.values(n.sensors).some(s => s.status === 'on')).length;
  const warningNodes = nodes.filter(n => getNodeStatus(n) === 'warning').length;
  const cautionNodes = nodes.filter(n => getNodeStatus(n) === 'intermediate').length;

  return (
    <div className="dark min-h-screen bg-black text-white p-6">
      <div className="max-w-[1800px] mx-auto">
        <div className="mb-8">
          <div className="flex items-center gap-3 mb-6">
            <Activity size={32} className="text-cyan-400" />
            <div>
              <h1 className="text-3xl">Environmental Monitoring System</h1>
              <div className="text-zinc-500">Real-time sensor data across all locations</div>
            </div>
          </div>

          <div className="grid grid-cols-4 gap-4 mb-6">
            <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-4">
              <div className="text-zinc-500 text-sm mb-1">Total Nodes</div>
              <div className="text-3xl">{totalNodes}</div>
            </div>
            <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-4">
              <div className="text-zinc-500 text-sm mb-1">Active Nodes</div>
              <div className="text-3xl text-emerald-400">{activeNodes}</div>
            </div>
            <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-4">
              <div className="text-zinc-500 text-sm mb-1">Caution Zones</div>
              <div className="text-3xl text-amber-400">{cautionNodes}</div>
            </div>
            <div className="rounded-lg bg-zinc-950 border border-zinc-800 p-4">
              <div className="text-zinc-500 text-sm mb-1">Warning Zones</div>
              <div className="flex items-center gap-2">
                <div className="text-3xl text-red-400">{warningNodes}</div>
                {warningNodes > 0 && <AlertTriangle size={20} className="text-red-400" />}
              </div>
            </div>
          </div>
        </div>

        <WarningZonesAlert nodes={nodes} />

        <SensorSummary nodes={nodes} />

        <h2 className="text-xl mb-4">Individual Node Details</h2>
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          {nodes.map(node => (
            <NodePanel key={node.id} node={node} />
          ))}
        </div>
      </div>
    </div>
  );
}