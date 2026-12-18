import { useEffect, useId, useState, type FormEvent } from 'react';
import {
  createPlot,
  fetchAlerts,
  fetchForecast,
  fetchPlots,
  fetchPresets,
  simulateColdWave,
} from './api';
import type { AlertRecord, CropType, DistrictPreset, HourlyPoint, Plot } from './types';

export function App() {
  const formHeadingId = useId();
  const [presets, setPresets] = useState<DistrictPreset[]>([]);
  const [plots, setPlots] = useState<Plot[]>([]);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [selectedPlotId, setSelectedPlotId] = useState<string>('');
  const [timeline, setTimeline] = useState<HourlyPoint[]>([]);
  const [peak, setPeak] = useState<HourlyPoint | null>(null);
  const [agentSummary, setAgentSummary] = useState<string>('');
  const [statusMsg, setStatusMsg] = useState<string>('Ready. Register a farm plot or simulate a cold wave.');
  const [busy, setBusy] = useState<boolean>(false);

  // Form state
  const [farmerName, setFarmerName] = useState('');
  const [locationName, setLocationName] = useState('Ludhiana, Punjab');
  const [lat, setLat] = useState('30.9010');
  const [lon, setLon] = useState('75.8573');
  const [cropType, setCropType] = useState<CropType>('potato');
  const [contact, setContact] = useState('');

  async function refreshAll() {
    const [presetList, plotList, alertList] = await Promise.all([
      fetchPresets(),
      fetchPlots(),
      fetchAlerts(),
    ]);
    setPresets(presetList);
    setPlots(plotList);
    setAlerts(alertList);
    if (plotList.length > 0 && !selectedPlotId) {
      setSelectedPlotId(plotList[0].plotId);
    }
  }

  useEffect(() => {
    refreshAll().catch((err) => setStatusMsg(`Backend unreachable: ${err.message}`));
  }, []);

  function applyPreset(p: DistrictPreset) {
    setLocationName(p.locationName);
    setLat(String(p.lat));
    setLon(String(p.lon));
    setCropType(p.defaultCrop);
  }

  async function handleCreatePlot(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      const plot = await createPlot({
        farmerName: farmerName.trim(),
        cropType,
        locationName: locationName.trim(),
        lat: Number(lat),
        lon: Number(lon),
        contact: contact.trim(),
        language: 'hi',
      });
      setFarmerName('');
      setContact('');
      setSelectedPlotId(plot.plotId);
      setStatusMsg(`Registered plot for ${plot.farmerName} in ${plot.locationName}.`);
      const [plotList, forecast] = await Promise.all([fetchPlots(), fetchForecast(plot.plotId)]);
      setPlots(plotList);
      setPeak(forecast.peak);
      setTimeline(forecast.timeline);
      setAgentSummary('Live 12-hour Open-Meteo overnight frost forecast loaded.');
    } catch (err) {
      setStatusMsg(`Error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleLiveForecast(plotId: string) {
    setBusy(true);
    setSelectedPlotId(plotId);
    try {
      const data = await fetchForecast(plotId);
      setPeak(data.peak);
      setTimeline(data.timeline);
      setAgentSummary(`Live Open-Meteo forecast for ${data.plot.locationName}: peak risk ${data.peak.riskScore}/100 (${data.peak.severity}).`);
      setStatusMsg(`Loaded live overnight forecast for ${data.plot.locationName}.`);
    } catch (err) {
      setStatusMsg(`Forecast error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  async function handleSimulateColdWave(plotId: string) {
    setBusy(true);
    setSelectedPlotId(plotId);
    try {
      const res = await simulateColdWave(plotId);
      setPeak(res.peak);
      setTimeline(res.timeline);
      setAgentSummary(res.agentSummary);
      setAlerts(await fetchAlerts());
      setStatusMsg(
        `Cold wave simulated for ${res.locationName} — Strands Agent decision: ${res.decision} (${res.peak.riskScore}/100).`
      );
    } catch (err) {
      setStatusMsg(`Simulation error: ${(err as Error).message}`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app-shell">
      <header className="header">
        <div>
          <h1>FrostWatch</h1>
          <p className="subtitle">
            Autonomous Cold-Wave &amp; Radiation Frost Action Agent for North Indian Farmers
          </p>
        </div>
        <div className="badge-row">
          <span className="pill">AWS Strands Agents</span>
          <span className="pill">DynamoDB + SNS + EventBridge</span>
          <span className="pill">100% Free-Tier Stack</span>
        </div>
      </header>

      <div className="status-banner" role="status" aria-live="polite">
        {statusMsg}
      </div>

      <main className="grid">
        <section>
          <div className="card">
            <h2 id={formHeadingId}>Register Farm Plot</h2>
            <div className="preset-row" aria-label="District quick presets">
              {presets.map((p) => (
                <button
                  key={p.locationName}
                  type="button"
                  className="preset-chip"
                  onClick={() => applyPreset(p)}
                >
                  {p.locationName}
                </button>
              ))}
            </div>

            <form onSubmit={handleCreatePlot} aria-labelledby={formHeadingId}>
              <div className="form-field">
                <label htmlFor="farmerName">Farmer Name</label>
                <input
                  id="farmerName"
                  name="farmerName"
                  type="text"
                  required
                  placeholder="e.g. Harpreet Singh"
                  value={farmerName}
                  onChange={(e) => setFarmerName(e.target.value)}
                />
              </div>

              <div className="form-field">
                <label htmlFor="locationName">Village / District</label>
                <input
                  id="locationName"
                  name="locationName"
                  type="text"
                  required
                  value={locationName}
                  onChange={(e) => setLocationName(e.target.value)}
                />
              </div>

              <div className="form-field">
                <label htmlFor="cropType">Winter Crop</label>
                <select
                  id="cropType"
                  name="cropType"
                  value={cropType}
                  onChange={(e) => setCropType(e.target.value as CropType)}
                >
                  <option value="potato">Potato (आलू) — Critical &le; 2.0&deg;C</option>
                  <option value="mustard">Mustard (सरसों) — Critical &le; 1.5&deg;C</option>
                  <option value="peas">Peas (मटर) — Critical &le; 1.8&deg;C</option>
                  <option value="wheat">Wheat Seedlings (गेहूं) — Critical &le; 0.5&deg;C</option>
                </select>
              </div>

              <div className="form-field">
                <label htmlFor="contact">Alert Contact (Email / ntfy)</label>
                <input
                  id="contact"
                  name="contact"
                  type="text"
                  placeholder="optional@example.com"
                  value={contact}
                  onChange={(e) => setContact(e.target.value)}
                />
              </div>

              <button type="submit" className="btn btn-primary" disabled={busy} style={{ width: '100%' }}>
                Register Plot &amp; Check Tonight
              </button>
            </form>
          </div>

          <div className="card">
            <h2>Registered Plots ({plots.length})</h2>
            {plots.length === 0 ? (
              <p className="muted">No plots yet. Register one above to start monitoring.</p>
            ) : (
              plots.map((p) => (
                <div
                  key={p.plotId}
                  className={`plot-item ${selectedPlotId === p.plotId ? 'selected' : ''}`}
                >
                  <strong>{p.farmerName}</strong> &middot; <span className="muted">{p.cropType}</span>
                  <div className="muted">{p.locationName} ({p.lat.toFixed(2)}, {p.lon.toFixed(2)})</div>
                  <div className="plot-actions">
                    <button
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={() => handleLiveForecast(p.plotId)}
                    >
                      Live Forecast
                    </button>
                    <button
                      type="button"
                      className="btn btn-danger"
                      disabled={busy}
                      onClick={() => handleSimulateColdWave(p.plotId)}
                    >
                      Simulate Cold Wave
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </section>

        <section>
          <div className="card">
            <h2>Overnight Frost Risk Timeline</h2>
            {!peak ? (
              <p className="muted">Select a plot and click &ldquo;Live Forecast&rdquo; or &ldquo;Simulate Cold Wave&rdquo;.</p>
            ) : (
              <>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                  <span className={`severity-badge sev-${peak.severity}`}>{peak.severity}</span>
                  <strong>Peak Risk: {peak.riskScore}/100</strong>
                  <span className="muted">
                    at {peak.time.replace('T', ' ')} &middot; {peak.tempC.toFixed(1)}&deg;C &middot; Dew {peak.dewPointC.toFixed(1)}&deg;C &middot; Wind {peak.windKmh.toFixed(1)} km/h
                  </span>
                </div>
                {agentSummary && (
                  <p style={{ marginBlock: '0.75rem 0' }}>
                    <strong>Strands Agent:</strong> {agentSummary}
                  </p>
                )}
                <div className="timeline-grid">
                  {timeline.map((pt) => (
                    <div key={pt.time} className="hour-box">
                      <div><strong>{pt.time.slice(11, 16)}</strong></div>
                      <div>{pt.tempC.toFixed(1)}&deg;C (Dew {pt.dewPointC.toFixed(1)}&deg;C)</div>
                      <div>Wind {pt.windKmh.toFixed(1)} km/h</div>
                      <div style={{ marginTop: '0.25rem' }}>
                        <span className={`severity-badge sev-${pt.severity}`}>{pt.riskScore}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>

          <div className="card">
            <h2>Bilingual Alert Feed ({alerts.length})</h2>
            {alerts.length === 0 ? (
              <p className="muted">No frost alerts dispatched yet. Click &ldquo;Simulate Cold Wave&rdquo; to test the full pipeline.</p>
            ) : (
              alerts.map((a) => (
                <article key={`${a.plotId}-${a.alertTimestamp}`} className="alert-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
                    <div>
                      <span className={`severity-badge sev-${a.severity}`}>{a.severity}</span>{' '}
                      <strong>{a.locationName}</strong> ({a.cropType})
                    </div>
                    <span className="muted">
                      {a.simulated ? 'Simulated Demo' : 'Live'} &middot; Score {a.riskScore}/100
                    </span>
                  </div>
                  {a.agentSummary && <p style={{ margin: '0.6rem 0' }}>{a.agentSummary}</p>}
                  <div style={{ display: 'grid', gap: '0.5rem', marginTop: '0.5rem' }}>
                    <div>
                      <strong>Actions (EN):</strong>
                      <ul style={{ margin: '0.25rem 0', paddingInlineStart: '1.25rem' }}>
                        {a.actionsEn.map((act, i) => <li key={i}>{act}</li>)}
                      </ul>
                    </div>
                    <div>
                      <strong>सुझाव (HI):</strong>
                      <ul style={{ margin: '0.25rem 0', paddingInlineStart: '1.25rem' }}>
                        {a.actionsHi.map((act, i) => <li key={i}>{act}</li>)}
                      </ul>
                    </div>
                  </div>
                </article>
              ))
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
export default App;
