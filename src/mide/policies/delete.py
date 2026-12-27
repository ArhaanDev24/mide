from .resample import ResamplePolicy


class DeletePolicy(ResamplePolicy):
    """Cut the chunk and carry on from what is left, once.

    When a chunk is caught before anything follows it, deleting it and continuing IS one resample.
    So this is the ablation of ResamplePolicy with no retries and no backtracking.
    """
    name = "delete"

    def __init__(self):
        super().__init__(attempts=1, backtrack=False)
