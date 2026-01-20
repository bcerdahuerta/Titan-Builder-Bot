import json
from models import BuildComponent

def validate_manifest():
    print("Validando build_manifest.json...")
    with open('build_manifest.json', 'r') as f:
        data = json.load(f)
    
    components = [BuildComponent(**item) for item in data]
    print(f"Éxito: {len(components)} componentes validados correctamente.")
    for comp in components:
        print(f" - {comp.component_type}: {comp.component_name} (Vendors: {[v.value for v in comp.preferred_vendors]})")

if __name__ == "__main__":
    try:
        validate_manifest()
    except Exception as e:
        print(f"Error en la validación: {e}")
