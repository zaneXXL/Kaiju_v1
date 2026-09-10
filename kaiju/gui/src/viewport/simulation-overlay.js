/**
 * Kaiju LCEM — Simulation Overlay System
 * Real-time FEA stress heatmaps and CFD streamline rendering
 * on top of the 3D geometry in the Three.js viewport.
 *
 * Renders:
 *  - FEA: Von Mises stress heatmap (vertex colors, Blue→Cyan→Green→Yellow→Red)
 *  - FEA: Displacement overlay (scaled deformation visualization)
 *  - CFD: Animated flow streamlines (colored tubes by velocity magnitude)
 *  - CFD: Pressure surface map (vertex colors)
 *  - CFD: Animated particles flowing along streamlines
 *  - Viewport overlay: color legend bar with labeled tick marks
 *
 * Author: ZaneOmotoye / Mantiz
 */

import * as THREE from 'three';

export class SimulationOverlay {
    /**
     * @param {THREE.Scene} scene - The main Three.js scene
     * @param {HTMLElement} legendContainer - DOM element for the color legend UI
     * @param {Function} onTooltip - Callback(x, y, label, value, unit) for point tooltips
     */
    constructor(scene, legendContainer, onTooltip) {
        this.scene = scene;
        this.legendContainer = legendContainer;
        this.onTooltip = onTooltip;

        // Groups for organized scene management
        this.heatmapGroup = new THREE.Group();
        this.heatmapGroup.name = 'sim_heatmap';
        this.streamlineGroup = new THREE.Group();
        this.streamlineGroup.name = 'sim_streamlines';
        this.particleGroup = new THREE.Group();
        this.particleGroup.name = 'sim_particles';
        this.deformationGroup = new THREE.Group();
        this.deformationGroup.name = 'sim_deformation';

        scene.add(this.heatmapGroup);
        scene.add(this.streamlineGroup);
        scene.add(this.particleGroup);
        scene.add(this.deformationGroup);

        // Animation state
        this._particleSystems = [];
        this._animFrameId = null;
        this._isAnimating = false;

        // Current overlays
        this._currentQuantity = null;
        this._currentUnit = null;
        this._minValue = 0;
        this._maxValue = 1;
    }

    // ═══════════════════════════════════════════════════════
    // FEA STRESS HEATMAP
    // ═══════════════════════════════════════════════════════

    /**
     * Apply FEA stress (or any scalar) heatmap to the viewport.
     * Colors each vertex based on its scalar value using the jet colormap.
     *
     * @param {Object} vertexColorData - { nodes, colors, scalar_values, min_value, max_value, unit, quantity }
     * @param {THREE.Mesh} [targetMesh] - Optional: apply to specific mesh. If null, creates overlay mesh.
     */
    applyFEAHeatmap(vertexColorData, targetMesh = null) {
        this.clearHeatmap();
        this._currentQuantity = vertexColorData.quantity;
        this._currentUnit = vertexColorData.unit;
        this._minValue = vertexColorData.min_value;
        this._maxValue = vertexColorData.max_value;

        const { nodes, colors } = vertexColorData;

        if (!nodes || nodes.length === 0) {
            console.warn('[SimulationOverlay] No node data in FEA result.');
            return;
        }

        // Build vertex-colored geometry from simulation nodes
        const geometry = new THREE.BufferGeometry();
        const positions = new Float32Array(nodes.length * 3);
        const vertexColors = new Float32Array(nodes.length * 3);

        for (let i = 0; i < nodes.length; i++) {
            positions[i * 3]     = nodes[i][0];
            positions[i * 3 + 1] = nodes[i][1];
            positions[i * 3 + 2] = nodes[i][2];
            vertexColors[i * 3]     = colors[i][0];
            vertexColors[i * 3 + 1] = colors[i][1];
            vertexColors[i * 3 + 2] = colors[i][2];
        }

        geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
        geometry.setAttribute('color', new THREE.BufferAttribute(vertexColors, 3));
        geometry.computeVertexNormals();

        // If a target mesh exists, apply vertex colors directly to it
        if (targetMesh) {
            const existingGeo = targetMesh.geometry;
            if (existingGeo.attributes.position.count === nodes.length) {
                existingGeo.setAttribute('color', new THREE.BufferAttribute(vertexColors, 3));
                existingGeo.attributes.color.needsUpdate = true;

                // Swap material to vertex color mode
                const prevMat = targetMesh.material;
                targetMesh.material = new THREE.MeshPhongMaterial({
                    vertexColors: true,
                    side: THREE.DoubleSide,
                    shininess: 30,
                });
                targetMesh.userData._prevMaterial = prevMat;
                targetMesh.userData._simOverlayActive = true;
            }
        } else {
            // Create standalone heatmap point cloud (fallback)
            const material = new THREE.PointsMaterial({
                size: 0.5,
                vertexColors: true,
                sizeAttenuation: true,
            });
            const pointCloud = new THREE.Points(geometry, material);
            this.heatmapGroup.add(pointCloud);
        }

        // Render the color legend
        this._renderColorLegend(
            vertexColorData.min_value,
            vertexColorData.max_value,
            vertexColorData.unit,
            this._quantityLabel(vertexColorData.quantity)
        );
    }

    /**
     * Apply displacement deformation visualization.
     * Shows the warped shape of the part under load (scaled for visibility).
     *
     * @param {Object} displacementData - { nodes, displacement_vectors, scale_factor }
     * @param {THREE.Mesh} baseMesh
     */
    applyDeformationOverlay(displacementData, baseMesh, scaleFactor = 50) {
        this.clearDeformation();

        const { nodes, displacement_vectors } = displacementData;
        if (!nodes || !displacement_vectors) return;

        // Clone the base mesh and displace vertices
        const deformedGeo = baseMesh.geometry.clone();
        const positions = deformedGeo.attributes.position;

        for (let i = 0; i < Math.min(nodes.length, positions.count); i++) {
            const d = displacement_vectors[i] || [0, 0, 0];
            positions.setX(i, positions.getX(i) + d[0] * scaleFactor);
            positions.setY(i, positions.getY(i) + d[1] * scaleFactor);
            positions.setZ(i, positions.getZ(i) + d[2] * scaleFactor);
        }
        positions.needsUpdate = true;
        deformedGeo.computeVertexNormals();

        const deformedMesh = new THREE.Mesh(
            deformedGeo,
            new THREE.MeshPhongMaterial({
                color: 0x4fc3f7,
                wireframe: true,
                transparent: true,
                opacity: 0.4,
            })
        );
        deformedMesh.name = 'deformation_overlay';
        this.deformationGroup.add(deformedMesh);
    }

    // ═══════════════════════════════════════════════════════
    // CFD STREAMLINES
    // ═══════════════════════════════════════════════════════

    /**
     * Render CFD flow streamlines as colored tube geometry.
     * Tube color encodes velocity magnitude (blue=slow, red=fast).
     *
     * @param {Object} streamlineData - { lines: [{points, velocity_magnitude, pressure}...], min_velocity, max_velocity }
     */
    renderStreamlines(streamlineData) {
        this.clearStreamlines();

        const { lines, min_velocity, max_velocity } = streamlineData;
        if (!lines || lines.length === 0) {
            console.warn('[SimulationOverlay] No streamline data.');
            return;
        }

        const velocitySpan = Math.max(max_velocity - min_velocity, 1e-9);

        lines.forEach((line, idx) => {
            if (!line.points || line.points.length < 2) return;

            const points = line.points.map(p => new THREE.Vector3(p[0], p[1], p[2]));

            // Catmull-Rom spline for smooth streamline
            const curve = new THREE.CatmullRomCurve3(points);
            const segments = Math.max(points.length * 3, 20);

            const tubeGeo = new THREE.TubeGeometry(curve, segments, 0.08, 6, false);

            // Color by velocity magnitude using jet colormap
            const t = (line.velocity_magnitude - min_velocity) / velocitySpan;
            const color = this._jetColor(t);

            const mat = new THREE.MeshPhongMaterial({
                color,
                shininess: 60,
                transparent: true,
                opacity: 0.85,
            });

            const tube = new THREE.Mesh(tubeGeo, mat);
            tube.name = `streamline_${idx}`;
            tube.userData.velocityMagnitude = line.velocity_magnitude;
            tube.userData.pressure = line.pressure;
            this.streamlineGroup.add(tube);
        });

        // Render velocity legend
        this._renderColorLegend(
            min_velocity,
            max_velocity,
            'm/s',
            'Flow Velocity'
        );
    }

    /**
     * Animate particles flowing along streamlines.
     * Creates the "living flow" effect — dots moving along each streamline.
     *
     * @param {Object} streamlineData
     * @param {number} particlesPerLine - Number of animated particles per streamline
     */
    startParticleAnimation(streamlineData, particlesPerLine = 3) {
        this.stopParticleAnimation();

        const { lines } = streamlineData;
        if (!lines) return;

        this._particleSystems = [];

        lines.forEach(line => {
            if (!line.points || line.points.length < 2) return;

            const curve = new THREE.CatmullRomCurve3(
                line.points.map(p => new THREE.Vector3(p[0], p[1], p[2]))
            );

            // Stagger particles evenly along the curve
            for (let p = 0; p < particlesPerLine; p++) {
                const geo = new THREE.SphereGeometry(0.12, 6, 6);
                const mat = new THREE.MeshBasicMaterial({ color: 0xffffff });
                const sphere = new THREE.Mesh(geo, mat);
                this.particleGroup.add(sphere);

                this._particleSystems.push({
                    mesh: sphere,
                    curve,
                    t: p / particlesPerLine,  // Staggered start positions
                    speed: 0.001 * (0.5 + line.velocity_magnitude * 0.1),
                });
            }
        });

        this._isAnimating = true;
        this._animateParticles();
    }

    stopParticleAnimation() {
        this._isAnimating = false;
        if (this._animFrameId) {
            cancelAnimationFrame(this._animFrameId);
            this._animFrameId = null;
        }
        this.particleGroup.clear();
        this._particleSystems = [];
    }

    _animateParticles() {
        if (!this._isAnimating) return;

        this._particleSystems.forEach(ps => {
            ps.t = (ps.t + ps.speed) % 1.0;
            const pos = ps.curve.getPoint(ps.t);
            ps.mesh.position.copy(pos);
        });

        this._animFrameId = requestAnimationFrame(() => this._animateParticles());
    }

    // ═══════════════════════════════════════════════════════
    // COLOR LEGEND
    // ═══════════════════════════════════════════════════════

    /**
     * Render a vertical color legend bar in the viewport overlay.
     * Matches CalculiX CGX / ParaView style.
     */
    _renderColorLegend(minValue, maxValue, unit, title) {
        if (!this.legendContainer) return;

        const steps = 10;
        const gradientStops = [];
        for (let i = steps; i >= 0; i--) {
            const t = i / steps;
            const [r, g, b] = this._jetColorComponents(t);
            const hexColor = `rgb(${Math.round(r * 255)},${Math.round(g * 255)},${Math.round(b * 255)})`;
            gradientStops.push(hexColor);
        }

        const gradient = gradientStops.join(', ');

        // Build tick labels
        const ticks = [];
        for (let i = 0; i <= 5; i++) {
            const t = 1 - i / 5;
            const val = minValue + t * (maxValue - minValue);
            ticks.push({
                position: `${(i / 5) * 100}%`,
                label: this._formatValue(val, unit),
            });
        }

        this.legendContainer.innerHTML = `
            <div class="sim-legend" id="sim-color-legend">
                <div class="sim-legend__title">${this._escapeHtml(title)}</div>
                <div class="sim-legend__bar-wrap">
                    <div class="sim-legend__bar" style="background: linear-gradient(to bottom, ${gradient})"></div>
                    <div class="sim-legend__ticks">
                        ${ticks.map(t => `
                            <div class="sim-legend__tick" style="top:${t.position}">
                                <span class="sim-legend__tick-line"></span>
                                <span class="sim-legend__tick-label">${t.label}</span>
                            </div>
                        `).join('')}
                    </div>
                </div>
                <div class="sim-legend__unit">${this._escapeHtml(unit)}</div>
            </div>
        `;
        this.legendContainer.style.display = 'block';
    }

    hideLegend() {
        if (this.legendContainer) this.legendContainer.style.display = 'none';
    }

    // ═══════════════════════════════════════════════════════
    // CLEAR METHODS
    // ═══════════════════════════════════════════════════════

    clearHeatmap() {
        this.heatmapGroup.clear();
    }

    clearStreamlines() {
        this.streamlineGroup.clear();
    }

    clearDeformation() {
        this.deformationGroup.clear();
    }

    clearAll() {
        this.clearHeatmap();
        this.clearStreamlines();
        this.clearDeformation();
        this.stopParticleAnimation();
        this.hideLegend();
    }

    // ═══════════════════════════════════════════════════════
    // HELPERS
    // ═══════════════════════════════════════════════════════

    _jetColor(t) {
        const [r, g, b] = this._jetColorComponents(t);
        return new THREE.Color(r, g, b);
    }

    _jetColorComponents(t) {
        const r = Math.max(0, Math.min(1, 1.5 - Math.abs(4.0 * t - 3.0)));
        const g = Math.max(0, Math.min(1, 1.5 - Math.abs(4.0 * t - 2.0)));
        const b = Math.max(0, Math.min(1, 1.5 - Math.abs(4.0 * t - 1.0)));
        return [r, g, b];
    }

    _formatValue(val, unit) {
        if (Math.abs(val) >= 1e6) return `${(val / 1e6).toFixed(2)}M${unit}`;
        if (Math.abs(val) >= 1e3) return `${(val / 1e3).toFixed(2)}k${unit}`;
        return `${val.toFixed(2)} ${unit}`;
    }

    _quantityLabel(quantity) {
        const labels = {
            'von_mises_stress': 'Von Mises Stress',
            'displacement': 'Displacement',
            'temperature': 'Temperature',
            'pressure': 'Pressure',
            'velocity_magnitude': 'Flow Velocity',
            'mach_number': 'Mach Number',
            'safety_factor': 'Safety Factor',
        };
        return labels[quantity] || quantity;
    }

    _escapeHtml(str) {
        return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    /**
     * Dispose all Three.js objects properly to avoid memory leaks.
     */
    dispose() {
        this.clearAll();
        [this.heatmapGroup, this.streamlineGroup, this.particleGroup, this.deformationGroup].forEach(group => {
            this.scene.remove(group);
        });
    }
}
