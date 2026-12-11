import numpy as np
from sklearn.decomposition import DictionaryLearning

from domain.grid import split


def score(reference,scan,setup):
    cells=np.asarray(split(scan))
    model=DictionaryLearning(n_components=4,alpha=.08,max_iter=150,fit_algorithm="cd",
                             transform_algorithm="omp",transform_n_nonzero_coefs=1,random_state=70)
    model.fit(np.asarray(reference))
    rebuilt=model.transform(cells)@model.components_
    residuals=np.linalg.norm(cells-rebuilt,axis=1)/np.maximum(.001,np.linalg.norm(cells,axis=1))
    kinds=[]
    for cell,(error,mean) in enumerate(zip(residuals,cells.mean(axis=1),strict=True)):
        state="feasible"
        if mean<setup["transfer_min"]:
            state="weak_transfer"
        elif error>setup["reconstruction_max"]:
            state="structure_loss"
        kinds.append((cell,float(error),float(mean),state))
    return kinds
