declare module "urdf-loader" {
  import type * as THREE from "three";

  export interface URDFRobot extends THREE.Object3D {
    joints: Record<string, THREE.Object3D & { setJointValue: (value: number) => void }>;
    setJointValue: (jointName: string, value: number) => void;
  }

  export default class URDFLoader {
    constructor(manager?: THREE.LoadingManager);
    loadMeshCb: (
      path: string,
      manager: THREE.LoadingManager,
      material: THREE.Material,
      onComplete: (mesh: THREE.Object3D | null, err?: unknown) => void,
    ) => void;
    load(
      url: string,
      onComplete: (robot: URDFRobot) => void,
      onProgress?: (event: ProgressEvent) => void,
      onError?: (err: unknown) => void,
    ): void;
  }
}
