from kedro.pipeline import node, pipeline

from fraud_detection import nodes
from fraud_detection.schema import prepare_data


def register_pipelines():
    return {"__default__": pipeline([
        node(nodes.load_data, "params:data_path", "raw", name="load_data"),
        node(prepare_data, "raw", "prepared", name="prepare_data"),
        node(nodes.split_data, ["prepared", "params:seed"],
             ["train", "validation", "test"], name="split_data"),
        node(nodes.optimize, ["train", "validation", "parameters"], "selection", name="optimize"),
        node(nodes.train_final, ["train", "selection"], "model", name="train_final"),
        node(nodes.evaluate, ["model", "test", "params:threshold"], "metrics", name="evaluate"),
        node(nodes.save_artifacts,
             ["model", "selection", "metrics", "train", "validation", "test", "parameters"],
             "artifact_path", name="save_artifacts"),
    ])}
