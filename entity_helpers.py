from homeassistant.core import callback


def track_shipment_entities(coordinator, entry, async_add_entities, entity_factory):
    known_entities = set()

    @callback
    def _async_add_new_entities():
        data = coordinator.data or {}
        deleted_numbers = getattr(coordinator, "deleted_numbers", set())
        known_entities.difference_update(
            key for key in list(known_entities) if key[0] in deleted_numbers
        )
        entities = []
        for number in sorted(data):
            for entity in entity_factory(coordinator, number):
                unique_id = entity if isinstance(entity, str) else entity.unique_id
                key = (number, unique_id)
                if key in known_entities:
                    continue
                known_entities.add(key)
                entities.append(entity)
        if entities:
            async_add_entities(entities)

    _async_add_new_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_entities))
