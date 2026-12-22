from homeassistant.core import callback


def track_shipment_entities(coordinator, entry, async_add_entities, entity_factory):
    known_numbers = set()

    @callback
    def _async_add_new_entities():
        data = coordinator.data or {}
        known_numbers.difference_update(
            getattr(coordinator, "deleted_numbers", set())
        )
        new_numbers = sorted(set(data) - known_numbers)
        if not new_numbers:
            return
        known_numbers.update(new_numbers)
        entities = []
        for number in new_numbers:
            entities.extend(entity_factory(coordinator, number))
        async_add_entities(entities)

    _async_add_new_entities()
    entry.async_on_unload(coordinator.async_add_listener(_async_add_new_entities))
