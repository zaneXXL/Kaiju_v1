import * as THREE from "three";

export class SelectionController extends EventTarget {
  constructor(renderer, camera, getRoots) {
    super();
    this.renderer = renderer;
    this.camera = camera;
    this.getRoots = getRoots;
    this.raycaster = new THREE.Raycaster();
    this.pointer = new THREE.Vector2();
    this.pointerDown = null;
    this.onPointerDown = this.onPointerDown.bind(this);
    this.onPointerUp = this.onPointerUp.bind(this);

    renderer.domElement.addEventListener("pointerdown", this.onPointerDown);
    renderer.domElement.addEventListener("pointerup", this.onPointerUp);
  }

  onPointerDown(event) {
    this.pointerDown = { x: event.clientX, y: event.clientY };
  }

  onPointerUp(event) {
    if (!this.pointerDown) {
      return;
    }

    const dx = Math.abs(event.clientX - this.pointerDown.x);
    const dy = Math.abs(event.clientY - this.pointerDown.y);
    this.pointerDown = null;
    if (dx > 5 || dy > 5) {
      return;
    }

    const bounds = this.renderer.domElement.getBoundingClientRect();
    this.pointer.x = ((event.clientX - bounds.left) / bounds.width) * 2 - 1;
    this.pointer.y = -((event.clientY - bounds.top) / bounds.height) * 2 + 1;
    this.raycaster.setFromCamera(this.pointer, this.camera);

    const roots = this.getRoots();
    const intersections = this.raycaster.intersectObjects(roots, true);
    const hit = intersections.find((entry) => {
      let current = entry.object;
      while (current) {
        if (current.userData?.isKaijuObject && current.userData.objectId) {
          entry.object = current;
          return true;
        }
        current = current.parent;
      }
      return false;
    });

    this.dispatchEvent(
      new CustomEvent("select", {
        detail: {
          objectId: hit?.object?.userData?.objectId ?? null,
          point: hit
            ? {
                x: Number(hit.point.x.toFixed(3)),
                y: Number(hit.point.y.toFixed(3)),
                z: Number(hit.point.z.toFixed(3))
              }
            : null,
          normal: hit?.face?.normal
            ? {
                x: Number(hit.face.normal.x.toFixed(3)),
                y: Number(hit.face.normal.y.toFixed(3)),
                z: Number(hit.face.normal.z.toFixed(3))
              }
            : null
        }
      })
    );
  }

  dispose() {
    this.renderer.domElement.removeEventListener("pointerdown", this.onPointerDown);
    this.renderer.domElement.removeEventListener("pointerup", this.onPointerUp);
  }
}
