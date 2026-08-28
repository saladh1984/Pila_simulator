"""
simulation/discharge.py
=========================
Apertura de la compuerta inferior del recipiente: quita el cuerpo de la
compuerta de la simulacion para que la abertura central quede libre y
las particulas puedan caer a traves de ella.

NOTA sobre el metodo elegido: YADE permite tanto ELIMINAR un cuerpo
(O.bodies.erase(id)) como MOVERLO (por ejemplo con un motor que le de
velocidad). Usamos eliminacion directa para esta primera version: es el
metodo mas simple y robusto -- evita tener que decidir hacia donde mover
la compuerta sin que choque con las paredes o con las particulas que
estan cayendo. La compuerta es un cuerpo auxiliar (no representa material
granular que nos interese conservar), asi que eliminarla es una
simplificacion explicita y razonable (ver docs/methodology.md).
"""
from yade import *


def open_gate(bucket_ids):
    """
    Elimina el cuerpo de la compuerta (bucket_ids['gate']). Las repisas
    fijas (bucket_ids['shelf_neg'] / 'shelf_pos') NO se tocan: siguen
    conteniendo el material a los costados de la abertura, como en un
    hopper/tolva real.
    """
    gate_id = bucket_ids['gate']
    O.bodies.erase(gate_id)
    return gate_id
