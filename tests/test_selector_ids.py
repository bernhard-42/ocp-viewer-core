"""`edge_ids`, `face_ids`, `vertex_ids`: the viewer's indices of given shapes.

The inverse of `select_edges` and its siblings: both index the same
ocp-tessellate lists (`get_edges`, `get_faces`, `get_vertices`), which number
the viewer's components. build123d's own `edges()` drops degenerated edges, so
on a cone or a sphere its order differs from the viewer's; the helpers must
follow the viewer's.
"""

import pytest

bd = pytest.importorskip("build123d")

from ocp_viewer_core.selectors import (
    edge_ids,
    face_ids,
    select_edges,
    select_faces,
    select_vertices,
    vertex_ids,
)


def bracket():
    b = bd.Box(1, 2, 3) - bd.Plane.YZ * bd.Cylinder(0.4, 2)
    return bd.fillet(b.edges().filter_by(bd.GeomType.CIRCLE), radius=0.2)


@pytest.mark.parametrize(
    "shape", [bracket(), bd.Cone(2, 0, 3), bd.Sphere(1)], ids=["bracket", "cone", "sphere"]
)
def test_every_edge_face_and_vertex_round_trips(shape):
    n_edges = _count(shape, "edges")
    assert edge_ids(shape, select_edges(shape, range(n_edges))) == list(range(n_edges))
    n_faces = _count(shape, "faces")
    assert face_ids(shape, select_faces(shape, range(n_faces))) == list(range(n_faces))
    n_vertices = _count(shape, "vertices")
    assert vertex_ids(shape, select_vertices(shape, range(n_vertices))) == list(range(n_vertices))


def _count(shape, kind):
    from ocp_tessellate.ocp_utils import get_edges, get_faces, get_vertices

    getter = {"edges": get_edges, "faces": get_faces, "vertices": get_vertices}[kind]
    return len(list(getter(shape.wrapped)))


def test_what_a_selector_selects_in_viewer_ids():
    b = bracket()
    rims = b.edges().filter_by(bd.GeomType.CIRCLE)
    ids = edge_ids(b, rims)
    assert len(ids) == len(rims)
    assert [e.radius for e in select_edges(b, ids)] == [e.radius for e in rims]


def test_the_order_of_the_given_shapes_is_kept():
    b = bracket()
    assert edge_ids(b, select_edges(b, [7, 2, 5])) == [7, 2, 5]


def test_a_single_shape_is_taken_too():
    b = bracket()
    assert face_ids(b, select_faces(b, [3])[0]) == [3]


def test_a_cone_differs_from_build123d_order_and_the_viewer_order_wins():
    # build123d drops the degenerated apex edge, ocp-tessellate keeps it
    cone = bd.Cone(2, 0, 3)
    ids = edge_ids(cone, cone.edges())
    assert len(ids) == len(cone.edges())
    assert [select_edges(cone, [i])[0].length for i in ids] == [e.length for e in cone.edges()]


def test_a_shape_of_another_object_is_an_error_naming_its_position():
    b = bracket()
    other = bd.Box(5, 5, 5).edges()[0]
    with pytest.raises(ValueError, match="position 1"):
        edge_ids(b, [b.edges()[0], other])


def test_a_builder_is_taken_like_its_part():
    with bd.BuildPart() as builder:
        bd.Box(1, 1, 1)
    assert face_ids(builder, builder.part.faces()[2]) == face_ids(builder.part, builder.part.faces()[2])
