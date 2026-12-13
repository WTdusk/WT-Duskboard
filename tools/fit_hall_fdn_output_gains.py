"""Fit the four Hall FDN output-band gains from isolated basis renders."""
import argparse
import json
from pathlib import Path

import numpy as np

from analyse_hall_fdn_experiment import band_energy, read_f32

ROOT = Path(__file__).resolve().parents[1]


def nonnegative_fit(matrix, target):
    scale = np.maximum(target, 1e-30)
    weighted = matrix / scale[:, None]
    best = np.zeros(matrix.shape[1])
    best_error = float(np.linalg.norm(np.ones_like(target)))
    columns = matrix.shape[1]
    for mask in range(1, 1 << columns):
        active = [i for i in range(columns) if mask & (1 << i)]
        values = np.linalg.lstsq(weighted[:, active], np.ones_like(target), rcond=None)[0]
        if np.any(values < 0):
            continue
        trial = np.zeros(columns)
        trial[active] = np.minimum(values, 4096.0)
        error = float(np.linalg.norm(weighted @ trial - 1.0))
        if error < best_error:
            best, best_error = trial, error
    return best, best_error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', type=Path, required=True)
    args = parser.parse_args()
    folder = args.experiment if args.experiment.is_absolute() else ROOT / args.experiment
    folder = folder.resolve()
    reference = read_f32(folder / 'render-full/hall_default.f32')
    early = read_f32(folder / 'render-short-only/hall_default.f32')
    count = min(len(reference), len(early))
    reference, early = reference[:count], early[:count]
    target_tail = reference - early
    target_bands = band_energy(target_tail)
    components = []
    for band in range(4):
        basis = read_f32(folder / f'render-basis-{band}/hall_default.f32')[:count]
        components.append(band_energy(basis - early))
    matrix = np.column_stack(components)
    squared_gains, fit_error = nonnegative_fit(matrix, target_bands)
    gains = np.sqrt(squared_gains)
    model_path = folder / 'model-short-fdn.json'
    model = json.loads(model_path.read_text())
    for state in model['states']:
        state['output'] = gains.tolist()
    (folder / 'model-short-fdn-fitted.json').write_text(
        json.dumps(model, indent=2) + chr(10))
    predicted = matrix @ squared_gains
    report = {
        'basis_method': 'Nonnegative least squares on four broad spectral-band energies; ignores cross terms.',
        'band_order_hz': [[0, 250], [250, 1000], [1000, 5000], [5000, 20000]],
        'target_tail_band_energy': target_bands.tolist(),
        'fdn_basis_band_energy': matrix.tolist(),
        'fitted_output_gains': gains.tolist(),
        'predicted_band_energy_error_db':
            (10.0 * np.log10(np.maximum(predicted, 1e-30) /
                             np.maximum(target_bands, 1e-30))).tolist(),
        'relative_fit_error': fit_error,
        'note': 'Fitted at the default Hall parameter point; verify by rendering the combined output.'
    }
    (folder / 'gain-fit-report.json').write_text(json.dumps(report, indent=2) + chr(10))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
