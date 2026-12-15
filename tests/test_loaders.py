from loaders import load_catalogue, load_params, load_topologie


def test_loads_topology_and_catalogue():
    params = load_params()
    catalogue = load_catalogue()
    topology = load_topologie()

    assert len(catalogue) == 50
    assert len(catalogue["id"].unique()) == 50
    assert params["equipment"]["total"] == 50

    nodes = topology["nodes"]
    assert len([node for node in nodes if node["node_type"] == "access_point"]) == 3
    assert len([node for node in nodes if node["node_type"] == "passerelle"]) == 2

    catalogue_ids = set(catalogue["id"])
    topology_equipment_ids = {
        node["id"] for node in nodes if node.get("category") == "equipment"
    }
    assert len(topology_equipment_ids) == 50
    assert topology_equipment_ids <= catalogue_ids
    assert all(link["type"] in {"ethernet", "wifi"} for link in topology["links"])
    node_ids = {node["id"] for node in nodes}
    assert all(
        link["source"] in node_ids and link["destination"] in node_ids
        for link in topology["links"]
    )
    connected_ids = {
        endpoint
        for link in topology["links"]
        for endpoint in (link["source"], link["destination"])
    }
    assert topology_equipment_ids <= connected_ids
