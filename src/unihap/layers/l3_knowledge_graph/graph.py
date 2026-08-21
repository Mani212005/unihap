"""
==============================================================================
FILE: src/unihap/layers/l3_knowledge_graph/graph.py
MODULE: Layer 3 — Knowledge Graph & LOV Schema Modeling
PURPOSE:
    Represents catalog taxonomy schemas as a directed property graph using NetworkX.
    Models relationships:
      - (Classpath) -[:HAS_ATTRIBUTE]-> (Attribute)
      - (Attribute) -[:ALLOWS_VALUE]-> (AllowedValue)
      - (Synonym) -[:CANONICAL_SYNONYM]-> (AllowedValue)
    Provides canonical synonym traversal to map thousands of vendor variants
    to strictly controlled LOVs across Building Materials, Electrical, Tools,
    Appliances, and Plumbing.

CLASSES:
    - TaxonomyGraph: Directed graph modeling attributes, LOVs, and synonym bridges.
==============================================================================
"""

from typing import List, Optional

import networkx as nx


class TaxonomyGraph:
    """In-memory Knowledge Graph for multi-domain attribute schemas and canonical mappings."""

    def __init__(self):
        self.graph = nx.DiGraph()
        self._build_default_schema()

    def _add_category_schema(self, classpath: str, attributes: dict):
        """Adds a classpath's attribute schema, scoping each attribute (and its LOV
        edges) to a `(classpath, attribute)` node rather than a bare attribute-name
        node - otherwise attribute names shared across categories (e.g. "Series")
        would collide on one graph node and `get_allowed_values` would return the
        union of every category's values instead of just this classpath's."""
        self.graph.add_node(classpath, type="classpath")
        for attr, allowed_values in attributes.items():
            attr_node = (classpath, attr)
            self.graph.add_node(attr_node, type="attribute", name=attr)
            self.graph.add_edge(classpath, attr_node, relationship="HAS_ATTRIBUTE")
            for val in allowed_values:
                self.graph.add_node(val, type="allowed_value")
                self.graph.add_edge(attr_node, val, relationship="ALLOWS_VALUE")

    def _build_default_schema(self):
        """Initializes multi-category taxonomy and controlled LOVs."""
        # 1. Building Materials: Decking & Trimboards
        self._add_category_schema(
            "Building Materials > Decking & Railing > Composite Decking",
            {
                "Series": ["Transcend", "Enhance", "Select", "Lineage", "Vintage", "Harvest", "Reserve"],
                "Edge Profile": ["Grooved", "Square Edge", "Fascia"],
                "Color Family": ["Brown", "Gray", "Teak", "Coastal Bluff", "Jasper", "Biscayne", "Carmel"],
                "Material": ["Composite", "Capped Composite", "PVC", "Wood-Plastic Composite"],
                "Length": ["12 ft", "16 ft", "20 ft"],
                "Width": ["5.5 in", "7.25 in", "11.25 in", "3.5 in"],
                "Thickness": ["0.94 in", "1 in", "0.5 in"],
            },
        )

        # 2. Tools: Saw Blades & Accessories
        self._add_category_schema(
            "Tools > Power Tool Accessories > Saw Blades",
            {
                "Blade Diameter": ["7-1/4 in", "10 in", "12 in", "6-1/2 in", "8-1/4 in", "9 in"],
                "Tooth Count": ["24T", "40T", "60T", "80T", "14T", "18T"],
                "Blade Material": ["Carbide Tipped", "Bi-Metal", "High Speed Steel", "Diamond Grit"],
                "Arbor Size": ["5/8 in", "1 in", "Diamond Knockout"],
                "Application": ["Wood Cutting", "Metal Cutting", "Demolition", "Framing", "Fine Finish"],
            },
        )

        # 3. Electrical: Light Bulbs & Fixtures
        self._add_category_schema(
            "Electrical > Lighting > Light Bulbs",
            {
                "Wattage": ["60 W", "75 W", "100 W", "9 W", "12 W", "15 W", "40 W", "32 W", "54 W"],
                "Lumens": ["800 lm", "1100 lm", "1600 lm", "450 lm", "2800 lm"],
                "Bulb Base": ["E26 Medium", "E12 Candelabra", "GU10", "G9", "G13 Medium Bi-Pin"],
                "Color Temperature": ["2700 K", "3000 K", "4000 K", "5000 K", "6500 K"],
                "Dimmable": ["Yes", "No"],
            },
        )

        # 4. Plumbing: Kitchen & Bath Faucets
        self._add_category_schema(
            "Plumbing > Faucets > Kitchen Faucets",
            {
                "Finish": [
                    "Chrome",
                    "Matte Black",
                    "Stainless Steel",
                    "Brushed Nickel",
                    "Oil Rubbed Bronze",
                    "Polished Brass",
                ],
                "Handle Count": ["1", "2", "3"],
                "Flow Rate": ["1.5 GPM", "1.8 GPM", "2.2 GPM"],
                "Installation Type": ["Deck Mount", "Wall Mount", "Single Hole", "Centerset"],
                "Material": ["Brass", "Stainless Steel", "Zinc Alloy", "Plastic"],
                "Spout Reach": ["8 in", "8.5 in", "9 in", "9.5 in", "10 in"],
            },
        )

        # 5. Appliances: Dishwashers
        self._add_category_schema(
            "Appliances > Large Appliances > Dishwashers",
            {
                "Series": ["Professional Series", "Eco Series", "Gallery Series"],
                "Number of Wash Cycles": ["3", "4", "5", "6", "8"],
                "Voltage Rating": ["120 V", "240 V"],
                "Amperage Rating": ["10 A", "15 A", "20 A"],
                "Mounting Type": ["Built-in Mounting", "Leg Mounting", "Freestanding"],
                "Sound Level": ["41 dBA", "44 dBA", "47 dBA", "50 dBA"],
            },
        )

        # Synonyms
        synonyms = [
            ("SS", "Stainless Steel"),
            ("SST", "Stainless Steel"),
            ("Stnlss Stl", "Stainless Steel"),
            ("MB", "Matte Black"),
            ("Blk", "Matte Black"),
            ("BN", "Brushed Nickel"),
            ("1-Handle", "1"),
            ("Single Handle", "1"),
            ("2-Handle", "2"),
            ("Double Handle", "2"),
            ("1.8gpm", "1.8 GPM"),
            ("1.5gpm", "1.5 GPM"),
            ("120", "120 V"),
            ("120V", "120 V"),
            ("15", "15 A"),
            ("15A", "15 A"),
            ("10A", "10 A"),
            ("41DBA", "41 dBA"),
            ("47 dba", "47 dBA"),
            ("1/2 in", "0.5 in"),
            ('1/2"', "0.5 in"),
            ("18 in", "18 in"),
            ('18"', "18 in"),
            ("E26", "E26 Medium"),
            ("Medium Base", "E26 Medium"),
            ("Candelabra", "E12 Candelabra"),
            ("2700k", "2700 K"),
            ("3000k", "3000 K"),
            ("5000k", "5000 K"),
            ("Grooved", "Grooved"),
            ("Square", "Square Edge"),
        ]
        for syn, canon in synonyms:
            self.graph.add_node(syn, type="synonym")
            self.graph.add_edge(syn, canon, relationship="CANONICAL_SYNONYM")

    def get_allowed_attributes(self, classpath: str) -> List[str]:
        """Returns the list of valid attributes for a given Classpath."""
        if classpath in self.graph:
            attrs = [
                self.graph.nodes[target].get("name", target)
                for _, target, data in self.graph.out_edges(classpath, data=True)
                if data.get("relationship") == "HAS_ATTRIBUTE"
            ]
            if attrs:
                return attrs
        return ["Series", "Material", "Finish", "Length", "Width", "Voltage Rating", "Wattage"]

    def get_allowed_values(self, classpath: str, attribute: str) -> List[str]:
        """Returns the controlled LOV values for an attribute, scoped to the given
        Classpath - attribute names like "Series" are shared across categories, so
        looking this up without the classpath would return the union of every
        category's values instead of just this one's."""
        attr_node = (classpath, attribute)
        if attr_node in self.graph:
            return [
                target
                for _, target, data in self.graph.out_edges(attr_node, data=True)
                if data.get("relationship") == "ALLOWS_VALUE"
            ]
        return []

    def canonicalize_synonym(self, raw_value: str) -> Optional[str]:
        """Traverses synonym edges to return the canonical LOV value if present."""
        if raw_value in self.graph:
            for _, target, data in self.graph.out_edges(raw_value, data=True):
                if data.get("relationship") == "CANONICAL_SYNONYM":
                    return target
        return None
