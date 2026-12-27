// Shrinks a character GLB in place: drops redundant animation keys and quantises vertex data
// (KHR_mesh_quantization, read by three.js GLTFLoader without any decoder). Called by blender/people.py.
import {NodeIO} from '@gltf-transform/core';
import {ALL_EXTENSIONS} from '@gltf-transform/extensions';
import {resample, quantize, prune} from '@gltf-transform/functions';

const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
for (const file of process.argv.slice(2)) {
  const doc = await io.read(file);
  await doc.transform(
    resample({tolerance: 2e-4}),
    quantize({quantizePosition: 14, quantizeNormal: 8, quantizeTexcoord: 12, quantizeWeight: 8, quantizeColor: 8, quantizationVolume: 'scene'}),
    prune({keepAttributes: true, keepLeaves: true}),
  );
  await io.write(file, doc);
}
