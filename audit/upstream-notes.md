# Upstream review notes

- PyWinRT v3.2.1: upstream MIT license located at https://github.com/pywinrt/pywinrt/blob/v3.2.1/LICENSE (blob 09f9a09b1ed6862b422f8ec9eee0f9f5dead0f2e). Preserve notice; separate Microsoft redistributable and any other bundled third-party notices still need review.
- setuptools v84.2.1: upstream setup.py defines distutils-precedence.pth and the `_distutils_hack` shim. Source: https://github.com/pypa/setuptools/blob/v84.2.1/setup.py (blob fe33940f89b4bd5d7d7a896c70c42644cef147e7). Lines around definition:

```python
    _pth_contents = (
        textwrap
        .dedent(
            """
        import os
        var = 'SETUPTOOLS_USE_DISTUTILS'
        enabled = os.environ.get(var, 'local') == 'local'
        enabled and __import__('_distutils_hack').add_shim()
```

This explains the identified startup file; it does not prove the binary supply chain is safe. Distribution remains suspended.
