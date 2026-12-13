pkgname=reich-aur
pkgver=0.1.0
pkgrel=1
pkgdesc="Paru-like AUR helper with a local package database"
arch=('any')
url="https://github.com/CodyEdwin/reich-aur"
license=('MIT')
depends=('python')
optdepends=('python-ijson: database import'
            'base-devel: building AUR packages')
source=()
sha256sums=()

package() {
    install -d "$pkgdir/usr/lib" "$pkgdir/usr/bin"
    cp -R "$startdir/reich_aur" "$pkgdir/usr/lib/reich_aur"
    install -Dm755 "$startdir/bin/reich-aur" "$pkgdir/usr/bin/reich-aur"
    install -Dm644 "$startdir/LICENSE" \
        "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
