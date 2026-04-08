import { NodeData } from '../types';
import { AlertTriangle, MapPin } from 'lucide-react';
import { getNodeStatus } from '../utils/mockData';

interface WarningZonesAlertProps {
  nodes: NodeData[];
}

export function WarningZonesAlert({ nodes }: WarningZonesAlertProps) {
  const warningNodes = nodes.filter(n => getNodeStatus(n) === 'warning');
  const cautionNodes = nodes.filter(n => getNodeStatus(n) === 'intermediate');

  if (warningNodes.length === 0 && cautionNodes.length === 0) {
    return null;
  }

  return (
    <div className="space-y-3 mb-6">
      {warningNodes.length > 0 && (
        <div className="rounded-lg bg-red-950/30 border border-red-800/50 p-4">
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle size={20} className="text-red-400" />
            <h3 className="text-red-400">Critical Warning Zones ({warningNodes.length})</h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2">
            {warningNodes.map(node => {
              const warningSensors = Object.entries(node.sensors)
                .filter(([_, sensor]) => {
                  if (sensor.status === 'off') return false;
                  return sensor.current >= sensor.warningRange.min && sensor.current <= sensor.warningRange.max;
                })
                .map(([type]) => type.toUpperCase());

              return (
                <div key={node.id} className="rounded-md bg-red-900/20 border border-red-800/40 p-3">
                  <div className="text-red-300 mb-1">Node {node.id}</div>
                  <div className="flex items-center gap-1 text-xs text-red-400/80 mb-2">
                    <MapPin size={12} />
                    <span>{node.location}</span>
                  </div>
                  <div className="text-xs text-red-400">
                    Warning: {warningSensors.join(', ')}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {cautionNodes.length > 0 && (
        <div className="rounded-lg bg-amber-950/30 border border-amber-800/50 p-4">
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle size={18} className="text-amber-400" />
            <h3 className="text-amber-400">Caution Zones ({cautionNodes.length})</h3>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-2">
            {cautionNodes.map(node => {
              const cautionSensors = Object.entries(node.sensors)
                .filter(([_, sensor]) => {
                  if (sensor.status === 'off') return false;
                  return sensor.current >= sensor.intermediateRange.min && sensor.current <= sensor.intermediateRange.max;
                })
                .map(([type]) => type.toUpperCase());

              return (
                <div key={node.id} className="rounded-md bg-amber-900/20 border border-amber-800/40 p-3">
                  <div className="text-amber-300 mb-1">Node {node.id}</div>
                  <div className="flex items-center gap-1 text-xs text-amber-400/80 mb-2">
                    <MapPin size={12} />
                    <span>{node.location}</span>
                  </div>
                  <div className="text-xs text-amber-400">
                    Caution: {cautionSensors.join(', ')}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
