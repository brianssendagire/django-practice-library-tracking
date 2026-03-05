import random


def random_list(count=10):
    return [random.randint(1, 20) for _ in range(count)]


def list_comprehension_below_10(rand_list):
    return [num for num in rand_list if num < 10]


def list_comprehension_below_10_filtered(rand_list):
    return list(filter(lambda num: num < 10, rand_list))
