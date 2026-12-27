// CAD4Ai viewer entry (ES module): loads the libraries and hands them to the classic parts in appjs/*.js,
// which viewer.html runs after this module in a fixed order. See appjs/README.md for the map.
import * as THREE from 'three';
import { TrackballControls } from 'three/addons/controls/TrackballControls.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';
import { Line2 } from 'three/addons/lines/Line2.js';
import { LineMaterial } from 'three/addons/lines/LineMaterial.js';
import { LineGeometry } from 'three/addons/lines/LineGeometry.js';
import { LineSegments2 } from 'three/addons/lines/LineSegments2.js';
import { LineSegmentsGeometry } from 'three/addons/lines/LineSegmentsGeometry.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { MeshBVH, acceleratedRaycast } from 'three-mesh-bvh';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { analyzeMesh, placeAnalysis, isRigid, v3, fmtv, fmtn, describeFace, describeEdge, featureWords, sameFaces, rimOf, markerLabel, markerRows } from './geom.js';
import * as ana from './analysis.js';

Object.assign(globalThis, { THREE, TrackballControls, STLLoader, Line2, LineMaterial, LineGeometry, LineSegments2, LineSegmentsGeometry, CSS2DRenderer, CSS2DObject, MeshBVH, acceleratedRaycast, EffectComposer, RenderPass, GTAOPass, OutputPass, analyzeMesh, placeAnalysis, isRigid, v3, fmtv, fmtn, describeFace, describeEdge, featureWords, sameFaces, rimOf, markerLabel, markerRows, ana });
