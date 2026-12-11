def indices(cell):
    row,col=divmod(cell,3)
    start=row*12+col*2
    return (start,start+1,start+6,start+7)


def split(values):
    return [[values[i] for i in indices(cell)] for cell in range(9)]


def replace(original,patches):
    result=original.copy()
    for block in patches:
        for position,value in zip(indices(block.cell),block.pixels,strict=True):
            result[position]=value
    return result
