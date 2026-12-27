"""Buduje wszystkie pliki terenu (T) w game/world. Uruchom: .venv/bin/python tools/world_build.py"""
import sys, time
import world_terrain, world_roads, world_water


def main():
    t = time.time()
    R = world_terrain.build()
    print('teren', round(time.time() - t, 1))
    import walks
    walks.apply(R)
    print('roads tris, verts', world_roads.build(R), round(time.time() - t, 1))
    print('water tris', world_water.build(R), round(time.time() - t, 1))
    try:
        import world_ground
        world_ground.build(R)
        print('ground', round(time.time() - t, 1))
    except ImportError as e:
        print(e)


if __name__ == '__main__':
    main()
