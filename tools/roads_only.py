"""rebuild roads.glb and the ground maps with the surveyed sidewalk changes (terrain comes out unchanged)"""
import world_terrain, world_roads, world_ground, walks

R = world_terrain.build()
walks.apply(R)
print('roads tris, verts', world_roads.build(R))
world_ground.build(R)
